"""Signed audit lines and the Ask login cookie."""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from gateway.ask_login import display_from_id_token, open_seal, seal, short_display_name, write_lab_tuples
from gateway.web import present_answer
from gateway.auditlog import append_signed, load_audit_key, public_audit_jwk, verify_file, verify_line
from gateway.tokens import mint_user_assertion, read_subject_token


class AuditTests(unittest.TestCase):
    def test_signed_line_and_hash_chain(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            key_path = root / "audit.pem"
            log_path = root / "audit.jsonl"
            load_audit_key(key_path)
            public = jwt.PyJWK.from_dict(public_audit_jwk()).key
            append_signed(log_path, {"decision": "allow", "subject": "alice", "ts": time.time()})
            append_signed(log_path, {"decision": "block", "subject": "bob", "ts": time.time()})
            self.assertIsNone(verify_file(log_path, public))
            lines = log_path.read_text().splitlines()
            first, err = verify_line(lines[0], public)
            self.assertIsNone(err)
            self.assertEqual(first["prev"], "")
            second, err = verify_line(lines[1], public)
            self.assertIsNone(err)
            self.assertTrue(second["prev"])
            tampered = json.loads(lines[1])
            tampered["decision"] = "allow"
            _record, err = verify_line(json.dumps(tampered), public)
            self.assertEqual(err, "audit signature does not match the line")


class LoginCookieTests(unittest.TestCase):
    def test_seal_round_trip(self) -> None:
        sealed = seal("session-1", "lab-secret")
        self.assertEqual(open_seal(sealed, "lab-secret"), "session-1")
        self.assertIsNone(open_seal(sealed, "other"))

    def test_hmac_lab_token_still_reads(self) -> None:
        token = mint_user_assertion("alice", ["accounts-payable"], "pay-gateway", "lab-hmac-secret")
        claims, err = read_subject_token(token, "lab-hmac-secret", None, "pay-gateway")
        self.assertIsNone(err)
        self.assertEqual(claims["sub"], "alice")

    def test_display_name_uses_id_token_username(self) -> None:
        self.assertEqual(short_display_name("alice@example.test"), "alice")
        self.assertEqual(display_from_id_token("", "entra-sub"), "entra-sub")

    def test_verified_id_token_sets_display_name(self) -> None:
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
        public["kid"] = "login-kid"
        now = int(time.time())
        token = jwt.encode(
            {
                "sub": "id-token-sub",
                "preferred_username": "alice@example.test",
                "aud": "lab-client",
                "iss": "https://issuer.example/v2.0",
                "iat": now,
                "exp": now + 600,
            },
            private,
            algorithm="RS256",
            headers={"kid": "login-kid"},
        )

        class Keys:
            def key_for(self, kid: str | None):
                if kid != "login-kid":
                    return None
                return jwt.PyJWK.from_dict(public)

            def refresh(self) -> None:
                return None

        env = {
            "ASK_OIDC_ISSUER": "https://issuer.example/v2.0",
            "ASK_OIDC_CLIENT_ID": "lab-client",
        }
        with patch.dict(os.environ, env), patch("gateway.ask_login._jwks", return_value=Keys()):
            self.assertEqual(display_from_id_token(token, "entra-sub"), "alice")

    def test_answer_keeps_issuer_id_and_shows_display_name(self) -> None:
        record = present_answer(
            "00u1aiv2pvk17WC7Y698",
            ["Everyone"],
            "Can we pay Northwind's packing-supplies invoice for 9800?",
            "spiffe://syndic.example/workload/ap-agent",
            {"passages": [{"text": "Pay a vendor invoice."}]},
            None,
            "Pay invoice 4411.",
            "",
            display="lab-alice",
        )
        self.assertEqual(record["person"], "00u1aiv2pvk17WC7Y698")
        self.assertEqual(record["display"], "lab-alice")
        self.assertEqual(record["asked"], "Asked by lab-alice through the AP agent")

    def test_login_tuples_write_one_by_one(self) -> None:
        written: list[list[dict]] = []

        def fake_write(api: str, store: str, model: str, action: str, tuples: list[dict]) -> None:
            written.append(tuples)

        with tempfile.TemporaryDirectory() as folder:
            env_path = Path(folder) / "fga.env"
            env_path.write_text("FGA_STORE_ID=store\nFGA_MODEL_ID=model\n")
            with patch.dict(os.environ, {"FGA_ENV_FILE": str(env_path)}), patch(
                "gateway.ask_login._fga_write", side_effect=fake_write
            ):
                write_lab_tuples("entra-sub", "group-guid")
        self.assertEqual(len(written), 11)
        self.assertTrue(all(len(item) == 1 for item in written))
        self.assertEqual(written[0][0]["user"], "user:entra-sub")


if __name__ == "__main__":
    unittest.main()
