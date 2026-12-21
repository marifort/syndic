"""Adversarial regression checks on Syndic's own trust boundaries.

Covers four boundaries the gateway enforces:
1. Identity & delegation: cross-workload OBO replay (confused deputy),
   RS256/HS256 algorithm confusion, re-exchange under an OIDC issuer,
   subject/group smuggling, and cross-trust-domain workload tokens.
2. Signed audit chain: unsigned line injected after signing starts,
   deleted middle line, reordered lines, and wrong verification key.
3. Query & write boundaries: filtering on decide columns, SQL/type/NaN
   smuggling, LIKE wildcard escaping, and hostile write arguments.
4. Mid-call failure: Vault lease revocation and signed audit logging
   when a query throws after a dynamic role has been minted.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from gateway.auditlog import append_signed, load_audit_key, public_audit_jwk, verify_file, verify_line
from gateway.connectors import PredicateError, compile_query, connector_for
from gateway.record import coerce
from gateway.spiffe import verify_caller
from gateway.tokens import (
    JwksCache,
    actor_matches,
    authorize_exchange,
    issue_obo,
    read_subject_token,
    verify_obo,
)

AUD = "pay-gateway"
ISSUER = "https://issuer.example"
NOW = int(time.time())


def _rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(private, kid: str) -> dict:
    doc = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
    doc.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return doc


def _jwks(document: dict) -> JwksCache:
    return JwksCache("https://issuer.example/jwks", fetcher=lambda _url: document, ttl=3600)


def _person(private, kid: str, **claims) -> str:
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


def _raw_hs256(header: dict, payload: dict, key: bytes) -> str:
    def part(obj: dict) -> bytes:
        return jwt.utils.base64url_encode(json.dumps(obj, separators=(",", ":")).encode())

    signing_input = part(header) + b"." + part(payload)
    sig = jwt.utils.base64url_encode(hmac.new(key, signing_input, hashlib.sha256).digest())
    return (signing_input + b"." + sig).decode()


class ConfusedDeputyAndTokenEdgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.idp_key = _rsa_key()
        self.obo_key = _rsa_key()
        self.spire_key = _rsa_key()
        self.idp_jwks = _jwks({"keys": [_jwk(self.idp_key, "idp-1")]})
        self.spire_keys = {"spire-1": jwt.PyJWK(_jwk(self.spire_key, "spire-1"))}

    def test_cross_workload_obo_replay_is_refused(self) -> None:
        token = issue_obo(
            "alice",
            "spiffe://syndic.example/workload/ap-agent",
            ["accounts-payable"],
            "syndic",
            self.obo_key,
        )
        claims, err = verify_obo(token, self.obo_key.public_key(), "syndic")
        self.assertIsNone(err)
        self.assertIsNone(actor_matches(claims, "spiffe://syndic.example/workload/ap-agent"))
        self.assertEqual(
            actor_matches(claims, "spiffe://syndic.example/workload/notes-bot"),
            "actor does not match the workload",
        )

    def test_hs256_algorithm_confusion_with_public_pem_is_refused(self) -> None:
        idp_pem = self.idp_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        forged_person = _raw_hs256(
            {"alg": "HS256", "typ": "JWT", "kid": "idp-1"},
            {
                "sub": "alice",
                "groups": ["accounts-payable"],
                "aud": AUD,
                "iss": ISSUER,
                "iat": NOW,
                "exp": NOW + 600,
            },
            idp_pem,
        )
        _claims, err = read_subject_token(
            forged_person, "", self.obo_key.public_key(), AUD, issuer=ISSUER, jwks=self.idp_jwks,
        )
        self.assertEqual(err, "HMAC is refused")

        obo_pem = self.obo_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        forged_obo = _raw_hs256(
            {"alg": "HS256", "typ": "JWT", "kid": "syndic-obo"},
            {
                "sub": "alice",
                "act": {"sub": "spiffe://syndic.example/workload/ap-agent"},
                "groups": ["accounts-payable"],
                "aud": "syndic",
                "idtyp": "user",
                "grant": "obo",
                "exp": NOW + 120,
            },
            obo_pem,
        )
        _claims, err = verify_obo(forged_obo, self.obo_key.public_key(), "syndic")
        self.assertEqual(err, "not an on-behalf-of token")

    def test_exchanged_token_cannot_be_re_exchanged_under_oidc_issuer(self) -> None:
        obo = issue_obo(
            "alice",
            "spiffe://syndic.example/workload/ap-agent",
            ["accounts-payable"],
            "syndic",
            self.obo_key,
        )
        _claims, err = read_subject_token(
            obo, "", self.obo_key.public_key(), AUD, issuer=ISSUER, jwks=self.idp_jwks,
        )
        self.assertEqual(err, "token has already been exchanged")

    def test_subject_and_group_smuggling_are_refused(self) -> None:
        bad_subjects = [
            "user:alice",
            "../alice",
            "alice;DROP",
            "alice bob",
            "\u0430lice",  # Cyrillic 'а' homoglyph
            "a" * 65,
        ]
        for bad in bad_subjects:
            with self.subTest(sub=bad):
                token = _person(self.idp_key, "idp-1", sub=bad)
                _claims, err = read_subject_token(
                    token, "", self.obo_key.public_key(), AUD, issuer=ISSUER, jwks=self.idp_jwks,
                )
                self.assertEqual(err, "subject is not a person id")

        for bad_groups in (["   "], ["", "accounts-payable"], [123], {"role": "ap"}):
            with self.subTest(groups=bad_groups):
                token = _person(self.idp_key, "idp-1", groups=bad_groups)
                _claims, err = read_subject_token(
                    token, "", self.obo_key.public_key(), AUD, issuer=ISSUER, jwks=self.idp_jwks,
                )
                self.assertEqual(err, "assertion has no group")

    def test_authorize_exchange_blocks_act_claim_and_wrong_audience(self) -> None:
        claims = {
            "sub": "alice",
            "idtyp": "user",
            "groups": ["accounts-payable"],
            "act": {"sub": "spiffe://syndic.example/workload/ap-agent"},
        }
        self.assertEqual(
            authorize_exchange(claims, "spiffe://syndic.example/workload/ap-agent", "syndic", resource_audience="syndic"),
            "actor is already in the delegation chain",
        )
        clean = {"sub": "alice", "idtyp": "user", "groups": ["accounts-payable"]}
        self.assertIn(
            "other-aud",
            authorize_exchange(clean, "spiffe://syndic.example/workload/ap-agent", "other-aud", resource_audience="syndic") or "",
        )

    def test_cross_trust_domain_spiffe_and_malformed_sa_are_refused(self) -> None:
        evil_svid = jwt.encode(
            {"sub": "spiffe://evil.example/workload/ap-agent", "aud": AUD, "exp": NOW + 60},
            self.spire_key,
            algorithm="RS256",
            headers={"kid": "spire-1"},
        )
        _sub, err = verify_caller(evil_svid, self.spire_keys, AUD, "syndic.example")
        self.assertIn("outside trust domain", err or "")

        sa_keys = _jwks({"keys": [_jwk(self.spire_key, "k8s-1")]})
        bad_sa = jwt.encode(
            {
                "sub": "system:serviceaccount:AP:bad_name",
                "iss": "https://kubernetes.default.svc",
                "aud": AUD,
                "exp": NOW + 60,
            },
            self.spire_key,
            algorithm="RS256",
            headers={"kid": "k8s-1"},
        )
        _sub, err = verify_caller(
            bad_sa, self.spire_keys, AUD, "syndic.example",
            sa_issuer="https://kubernetes.default.svc", sa_keys=sa_keys,
        )
        self.assertEqual(err, "service account subject is not namespace and name")


class AuditChainTamperTests(unittest.TestCase):
    def test_unsigned_tail_after_signed_line_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            load_audit_key(root / "audit.pem")
            public = jwt.PyJWK.from_dict(public_audit_jwk()).key
            log_path = root / "audit.jsonl"

            # A legacy unsigned line before signing starts is allowed.
            log_path.write_text(json.dumps({"decision": "allow", "subject": "legacy"}) + "\n")
            append_signed(log_path, {"decision": "allow", "subject": "alice", "ts": time.time()})
            self.assertIsNone(verify_file(log_path, public))

            # An unsigned line appended after a signed line must be refused.
            with log_path.open("a") as handle:
                handle.write(json.dumps({"decision": "allow", "subject": "forged"}) + "\n")
            self.assertEqual(verify_file(log_path, public), "audit line is unsigned")

    def test_deleted_middle_line_and_reordered_lines_break_chain(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            load_audit_key(root / "audit.pem")
            public = jwt.PyJWK.from_dict(public_audit_jwk()).key
            log_path = root / "audit.jsonl"

            for subject in ("alice", "bob", "auditor"):
                append_signed(log_path, {"decision": "allow", "subject": subject, "ts": time.time()})
            lines = log_path.read_text().splitlines()
            self.assertIsNone(verify_file(log_path, public))

            # Delete middle line.
            deleted = root / "deleted.jsonl"
            deleted.write_text("\n".join([lines[0], lines[2]]) + "\n")
            self.assertEqual(verify_file(deleted, public), "audit hash chain is broken")

            # Swap two signed lines.
            swapped = root / "swapped.jsonl"
            swapped.write_text("\n".join([lines[1], lines[0], lines[2]]) + "\n")
            self.assertEqual(verify_file(swapped, public), "audit hash chain is broken")

            # Verify against a different key.
            other_public = _rsa_key().public_key()
            _rec, err = verify_line(lines[0], other_public)
            self.assertEqual(err, "audit signature is refused")


class ConnectorAndWriteBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.invoice = connector_for("invoice")

    def test_decide_columns_and_sql_smuggling_in_where_are_refused(self) -> None:
        for column in ("vendor_status", "po_id", "po_remaining"):
            with self.subTest(column=column):
                with self.assertRaises(PredicateError) as ctx:
                    compile_query(self.invoice, [{"column": column, "op": "eq", "value": "approved"}])
                self.assertIn("decides the row", str(ctx.exception))

        hostile_filters = [
            [{"column": "vendor; DROP TABLE invoices", "op": "eq", "value": "northwind"}],
            [{"column": "amount", "op": "gt", "value": 100}],
            [{"column": "amount", "op": "eq", "value": True}],
            [{"column": "amount", "op": "eq", "value": "NaN"}],
            [{"column": "amount", "op": "eq", "value": "Infinity"}],
            [{"column": "vendor", "op": "contains", "value": "   "}],
            [{"column": "vendor", "op": "contains", "value": "a" * 81}],
            [{"column": "vendor", "op": "eq", "value": "northwind"}] * 9,
            {"column": "vendor", "op": "eq", "value": "northwind"},
        ]
        for bad in hostile_filters:
            with self.subTest(where=bad):
                with self.assertRaises(PredicateError):
                    compile_query(self.invoice, bad)

    def test_like_wildcards_and_quotes_are_neutralized(self) -> None:
        sql, params, _shown = compile_query(
            self.invoice,
            [{"column": "vendor", "op": "contains", "value": "%_\\north'wind"}],
        )
        self.assertIn("lower(row.vendor) LIKE %s", sql)
        self.assertNotIn("north'wind", sql)
        self.assertEqual(params, [r"\%\_\\north'wind".join(("%", "%"))])

        _sql, wildcard_params, _shown = compile_query(
            self.invoice,
            [{"column": "vendor", "op": "contains", "value": "%"}],
        )
        self.assertEqual(wildcard_params, [r"%\%%"])

    def test_write_coerce_refuses_booleans_negatives_nan_and_sql_strings(self) -> None:
        write = self.invoice.write
        self.assertIsNotNone(write)
        bad_payloads = [
            {"vendor": "Northwind", "amount": True},
            {"vendor": "Northwind", "amount": -10},
            {"vendor": "Northwind", "amount": 0},
            {"vendor": "Northwind", "amount": "NaN"},
            {"vendor": "Northwind", "amount": "Infinity"},
            {"vendor": "Northwind", "amount": "999999999999999"},
            {"vendor": "Northwind", "amount": 100, "po_id": True},
            {"vendor": "Northwind", "amount": 100, "invoice_id": "4411 OR 1=1"},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                values, err = coerce(write, payload)
                self.assertIsNone(values)
                self.assertIn("Nothing was written.", err or "")


class VaultMidCallFailureTests(unittest.TestCase):
    def test_mid_call_error_revokes_lease_and_writes_signed_audit(self) -> None:
        previous_vault = os.environ.get("VAULT_ADDR")
        os.environ.setdefault("VAULT_ADDR", "http://127.0.0.1:8211")
        try:
            import gateway.app as gw
        finally:
            if previous_vault is None:
                os.environ.pop("VAULT_ADDR", None)
            else:
                os.environ["VAULT_ADDR"] = previous_vault

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            load_audit_key(root / "audit.pem")
            public = jwt.PyJWK.from_dict(public_audit_jwk()).key
            audit_path = root / "audit.jsonl"
            role_path = root / "last_role.txt"

            sent: list[tuple[int, dict]] = []
            handler = gw.Handler.__new__(gw.Handler)
            handler._send = lambda status, body: sent.append((status, body))  # type: ignore[method-assign]

            revoked: list[tuple[str, str]] = []
            with (
                patch.object(gw, "AUDIT_PATH", audit_path),
                patch.object(gw, "ROLE_PATH", role_path),
                patch.object(gw, "vault_revoke", side_effect=lambda tok, lid: revoked.append((tok, lid))),
            ):
                handler._vault_failed(
                    1, "alice", "spiffe://syndic.example/workload/ap-agent", "accounts-payable",
                    "ap-invoice-match", "match_invoice", [],
                    RuntimeError("postgres query failed"),
                    "v-jwt-ap-123", "database/creds/ap-invoice-match/lease-1", "vault-tok",
                    "SELECT", "ledger",
                )

            self.assertEqual(revoked, [("vault-tok", "database/creds/ap-invoice-match/lease-1")])
            self.assertEqual(role_path.read_text().strip(), "v-jwt-ap-123")
            self.assertEqual(sent[0][0], 500)
            self.assertIsNone(verify_file(audit_path, public))
            line = json.loads(audit_path.read_text().splitlines()[0])
            self.assertEqual(line["decision"], "error")
            self.assertEqual(line["subject"], "alice")

            # Also verify behavior when vault_revoke itself fails (role lives until TTL, audit still signed).
            sent.clear()
            with (
                patch.object(gw, "AUDIT_PATH", audit_path),
                patch.object(gw, "ROLE_PATH", role_path),
                patch.object(gw, "vault_revoke", side_effect=RuntimeError("vault unreachable")),
            ):
                handler._vault_failed(
                    2, "alice", "spiffe://syndic.example/workload/ap-agent", "accounts-payable",
                    "ap-invoice-match", "match_invoice", [],
                    RuntimeError("postgres query failed"),
                    "v-jwt-ap-456", "database/creds/ap-invoice-match/lease-2", "vault-tok",
                    "SELECT", "ledger",
                )

            self.assertEqual(sent[0][0], 500)
            self.assertIsNone(verify_file(audit_path, public))
            second = json.loads(audit_path.read_text().splitlines()[1])
            self.assertTrue(any("revoke failed" in h.get("detail", "") for h in second["hops"]))


if __name__ == "__main__":
    unittest.main()
