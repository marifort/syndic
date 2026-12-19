"""The checks a reviewer asks for before looking at payable.

The lab person token stays HMAC. An issuer token is checked for issuer,
audience, expiry, and signature, and alg none and HMAC are refused. A
projected service-account token is accepted beside a SPIFFE JWT. The
delegated token is signed by the gateway key. A down Vault or OpenFGA is a
refusal, and the check line says the role was minted, the query ran, the
session was stamped, and the role is absent from pg_roles.
"""
from __future__ import annotations

import json
import os
import time
import unittest
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from gateway.check import acceptance_line, issuer_findings
from gateway.failclosed import FGA_DOWN, VAULT_DOWN, block_record, check_line, refusal_reason
from gateway.fga import agent_object
from gateway.spiffe import verify_caller
from gateway.tokens import (
    JwksCache,
    OBO_KID,
    ensure_signing_key,
    issue_obo,
    mint_user_assertion,
    public_jwk,
    read_subject_token,
    verify_obo,
)
from urllib.error import URLError


AUD = "pay-gateway"
ISSUER = "https://issuer.example"
NOW = int(time.time())


def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwk_for(private, kid: str) -> dict:
    document = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
    document.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return document


def cache_of(document: dict) -> JwksCache:
    return JwksCache("https://issuer.example/jwks", fetcher=lambda _url: document, ttl=3600)


def person(private, kid: str, **claims) -> str:
    body = {
        "sub": "alice",
        "groups": ["accounts-payable"],
        "aud": AUD,
        "iss": ISSUER,
        "iat": NOW,
        "exp": NOW + 600,
    }
    body.update(claims)
    return jwt.encode(body, private, algorithm="RS256", headers={"kid": kid})


def unsigned(payload: dict) -> str:
    def part(value: dict) -> str:
        raw = json.dumps(value, separators=(",", ":")).encode()
        return jwt.utils.base64url_encode(raw).decode()
    return part({"alg": "none", "typ": "JWT"}) + "." + part(payload) + "."


class PersonTests(unittest.TestCase):
    def test_lab_hmac_still_verifies(self) -> None:
        secret = "lab-hmac-secret"
        token = mint_user_assertion("alice", ["accounts-payable"], AUD, secret)
        claims, err = read_subject_token(token, secret, None, AUD)
        self.assertIsNone(err)
        self.assertEqual(claims["sub"], "alice")
        self.assertEqual(claims["groups"], ["accounts-payable"])

    def test_issuer_token_verifies_and_refuses_the_lab_paths(self) -> None:
        private = rsa_key()
        keys = cache_of({"keys": [jwk_for(private, "okta-1")]})
        token = person(private, "okta-1")
        claims, err = read_subject_token(token, "lab-hmac-secret", None, AUD, issuer=ISSUER, jwks=keys)
        self.assertIsNone(err)
        self.assertEqual(claims["sub"], "alice")
        self.assertEqual(claims["idtyp"], "user")

        hmac = mint_user_assertion("alice", ["accounts-payable"], AUD, "lab-hmac-secret")
        _claims, err = read_subject_token(hmac, "lab-hmac-secret", None, AUD, issuer=ISSUER, jwks=keys)
        self.assertEqual(err, "HMAC is refused")

        _claims, err = read_subject_token(unsigned({"sub": "alice", "aud": AUD}), "", None, AUD, issuer=ISSUER, jwks=keys)
        self.assertEqual(err, "alg none is refused")

    def test_issuer_audience_expiry_and_unknown_key(self) -> None:
        private = rsa_key()
        keys = cache_of({"keys": [jwk_for(private, "okta-1")]})
        _claims, err = read_subject_token(person(private, "okta-1", aud="other"), "", None, AUD, issuer=ISSUER, jwks=keys)
        self.assertIn("other", err or "")
        _claims, err = read_subject_token(
            person(private, "okta-1", iss="https://evil.example"), "", None, AUD, issuer=ISSUER, jwks=keys,
        )
        self.assertIn("evil.example", err or "")
        _claims, err = read_subject_token(
            person(private, "okta-1", exp=NOW - 60), "", None, AUD, issuer=ISSUER, jwks=keys,
        )
        self.assertEqual(err, "subject token expired")
        _claims, err = read_subject_token(person(private, "missing"), "", None, AUD, issuer=ISSUER, jwks=keys)
        self.assertEqual(err, "unknown signing key 'missing'")

    def test_unknown_key_refreshes_once(self) -> None:
        private = rsa_key()
        served = {"keys": [jwk_for(rsa_key(), "old")]}

        def fetcher(_url: str) -> dict:
            return {"keys": list(served["keys"])}

        keys = JwksCache("https://issuer.example/jwks", fetcher=fetcher, ttl=3600)
        keys.refresh()
        served["keys"] = [jwk_for(private, "okta-1")]
        claims, err = read_subject_token(person(private, "okta-1"), "", None, AUD, issuer=ISSUER, jwks=keys)
        self.assertIsNone(err)
        self.assertEqual(claims["sub"], "alice")

    def test_app_token_and_missing_group_are_refused(self) -> None:
        private = rsa_key()
        keys = cache_of({"keys": [jwk_for(private, "okta-1")]})
        _claims, err = read_subject_token(
            person(private, "okta-1", idtyp="app"), "", None, AUD, issuer=ISSUER, jwks=keys,
        )
        self.assertEqual(err, "app-only token has no person")
        _claims, err = read_subject_token(
            person(private, "okta-1", groups=[]), "", None, AUD, issuer=ISSUER, jwks=keys,
        )
        self.assertEqual(err, "assertion has no group")

    def test_a_string_group_is_a_list(self) -> None:
        private = rsa_key()
        keys = cache_of({"keys": [jwk_for(private, "okta-1")]})
        claims, err = read_subject_token(
            person(private, "okta-1", groups="accounts-payable"), "", None, AUD, issuer=ISSUER, jwks=keys,
        )
        self.assertIsNone(err)
        self.assertEqual(claims["groups"], ["accounts-payable"])

    def test_exchanged_token_is_not_a_person(self) -> None:
        private = rsa_key()
        token = issue_obo("alice", "spiffe://syndic.example/workload/ap-agent", ["accounts-payable"], "syndic", private)
        _claims, err = read_subject_token(token, "lab", private.public_key(), AUD)
        self.assertEqual(err, "token has already been exchanged")


class OboTests(unittest.TestCase):
    def test_gateway_key_signs_and_the_public_jwk_verifies(self) -> None:
        directory = Path(self.id().replace(".", "_"))
        path = Path("/tmp") / directory / "obo-private.pem"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.unlink()
        private, jwk = ensure_signing_key(path)
        self.assertEqual(jwk["kid"], OBO_KID)
        self.assertEqual(jwk["alg"], "RS256")
        token = issue_obo("alice", "spiffe://syndic.example/workload/ap-agent", ["accounts-payable"], "syndic", private)
        claims, err = verify_obo(token, private.public_key(), "syndic")
        self.assertIsNone(err)
        self.assertEqual(claims["sub"], "alice")
        again, err = verify_obo(token, RSAAlgorithm.from_jwk(json.dumps(public_jwk(private.public_key()))), "syndic")
        self.assertIsNone(err)
        self.assertEqual(again["act"]["sub"], "spiffe://syndic.example/workload/ap-agent")
        hmac = jwt.encode(
            {"sub": "alice", "act": {"sub": "x"}, "groups": ["accounts-payable"], "aud": "syndic", "exp": NOW + 60, "idtyp": "user", "grant": "obo"},
            "shared-secret",
            algorithm="HS256",
        )
        _claims, err = verify_obo(hmac, private.public_key(), "syndic")
        self.assertEqual(err, "not an on-behalf-of token")
        _claims, err = verify_obo(unsigned({"sub": "alice"}), private.public_key(), "syndic")
        self.assertEqual(err, "not an on-behalf-of token")
        self.assertTrue(path.stat().st_mode & 0o777 <= 0o600)


class WorkloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.private = rsa_key()
        self.jwk = jwk_for(self.private, "spire")
        self.spiffe_keys = {"spire": jwt.PyJWK(self.jwk)}

    def test_spiffe_jwt_still_verifies(self) -> None:
        token = jwt.encode(
            {"sub": "spiffe://syndic.example/workload/ap-agent", "aud": AUD, "exp": NOW + 60},
            self.private, algorithm="RS256", headers={"kid": "spire"},
        )
        subject, err = verify_caller(token, self.spiffe_keys, AUD, "syndic.example")
        self.assertIsNone(err)
        self.assertEqual(subject, "spiffe://syndic.example/workload/ap-agent")
        self.assertEqual(agent_object(subject or ""), "agent:ap-agent")

    def test_projected_service_account_jwt(self) -> None:
        keys = cache_of({"keys": [jwk_for(self.private, "cluster")]})
        token = jwt.encode(
            {
                "sub": "system:serviceaccount:ap:ap-agent",
                "iss": "https://kubernetes.default.svc",
                "aud": AUD,
                "exp": NOW + 60,
            },
            self.private, algorithm="RS256", headers={"kid": "cluster"},
        )
        subject, err = verify_caller(
            token, self.spiffe_keys, AUD, "syndic.example",
            sa_issuer="https://kubernetes.default.svc", sa_keys=keys,
        )
        self.assertIsNone(err)
        self.assertEqual(subject, "system:serviceaccount:ap:ap-agent")
        self.assertEqual(agent_object(subject or ""), "agent:ap-agent")

        _subject, err = verify_caller(
            token, self.spiffe_keys, "other-audience", "syndic.example",
            sa_issuer="https://kubernetes.default.svc", sa_keys=keys,
        )
        self.assertIn("audience", err or "")

        expired = jwt.encode(
            {
                "sub": "system:serviceaccount:ap:ap-agent",
                "iss": "https://kubernetes.default.svc",
                "aud": AUD,
                "exp": NOW - 60,
            },
            self.private, algorithm="RS256", headers={"kid": "cluster"},
        )
        _subject, err = verify_caller(
            expired, self.spiffe_keys, AUD, "syndic.example",
            sa_issuer="https://kubernetes.default.svc", sa_keys=keys,
        )
        self.assertEqual(err, "workload token expired")

        hmac = jwt.encode(
            {"sub": "system:serviceaccount:ap:ap-agent", "aud": AUD, "exp": NOW + 60},
            "shared", algorithm="HS256",
        )
        _subject, err = verify_caller(hmac, self.spiffe_keys, AUD, "syndic.example", sa_issuer="https://kubernetes.default.svc", sa_keys=keys)
        self.assertEqual(err, "HMAC is refused")
        _subject, err = verify_caller(unsigned({"sub": "system:serviceaccount:ap:ap-agent"}), {}, AUD, "syndic.example")
        self.assertEqual(err, "alg none is refused")
        bare = jwt.encode(
            {"sub": "system:serviceaccount:ap:ap-agent", "iss": "https://kubernetes.default.svc", "aud": AUD, "exp": NOW + 60},
            self.private, algorithm="RS256", headers={"kid": "cluster"},
        )
        _subject, err = verify_caller(bare, self.spiffe_keys, AUD, "syndic.example")
        self.assertEqual(err, "service account issuer is not configured")


class FailureTests(unittest.TestCase):
    def test_down_is_a_block_on_the_audit_line(self) -> None:
        self.assertEqual(refusal_reason(URLError("connection refused")), VAULT_DOWN)
        self.assertEqual(refusal_reason(RuntimeError(FGA_DOWN)), FGA_DOWN)
        self.assertIsNone(refusal_reason(RuntimeError("invoice id must be an integer")))
        record = block_record("alice", "accounts-payable", "spiffe://syndic.example/workload/ap-agent", "gw", "match_invoice", VAULT_DOWN, [])
        self.assertEqual(record["decision"], "block")
        self.assertEqual(record["reason"], VAULT_DOWN)
        self.assertFalse(record["vault_login"])
        self.assertNotIn("lease_id", record)
        self.assertEqual(check_line(VAULT_DOWN), f"{VAULT_DOWN} The refusal is written to the audit line.")
        self.assertEqual(check_line(FGA_DOWN), f"{FGA_DOWN} The refusal is written to the audit line.")

    def test_check_names_the_mint_the_query_the_stamp_and_pg_roles(self) -> None:
        self.assertEqual(
            acceptance_line("ap-invoice-match", "alice"),
            "minted ap-invoice-match and revoked, query ran, stamped alice, absent from pg_roles",
        )

    def test_hmac_beside_an_issuer_is_refused(self) -> None:
        previous_issuer = os.environ.get("IDP_ISSUER")
        previous_secret = os.environ.get("IDP_JWT_SECRET")
        os.environ["IDP_ISSUER"] = ISSUER
        os.environ["IDP_JWT_SECRET"] = "lab"
        try:
            self.assertEqual(
                issuer_findings(),
                [("refuse", "IDP_JWT_SECRET is set beside an issuer. HMAC is the lab path.")],
            )
            os.environ.pop("IDP_ISSUER")
            os.environ.pop("IDP_JWT_SECRET")
            self.assertEqual(issuer_findings(), [])
        finally:
            _restore("IDP_ISSUER", previous_issuer)
            _restore("IDP_JWT_SECRET", previous_secret)


def _restore(name: str, value: str | None) -> None:
    if value is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = value


if __name__ == "__main__":
    unittest.main()
