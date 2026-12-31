"""Unit tests for DPoP and step-up bindings."""
from __future__ import annotations

import json
import time
import unittest
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from gateway.dpop import jwk_thumbprint, verify_dpop_proof
from gateway.dpop_client import exchange_headers, mcp_headers, proof
from gateway.stepup import mint_step_up, verify_step_up


class BindingExampleTests(unittest.TestCase):
    def test_dpop_thumbprint_and_proof(self) -> None:
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
        thumb = jwk_thumbprint(jwk)
        htu = "http://gateway:9090/oauth/token"
        proof = jwt.encode(
            {"jti": uuid.uuid4().hex, "htm": "POST", "htu": htu, "iat": int(time.time())},
            private,
            algorithm="RS256",
            headers={"typ": "dpop+jwt", "jwk": jwk, "alg": "RS256"},
        )
        seen, err = verify_dpop_proof(proof, "POST", htu)
        self.assertIsNone(err)
        self.assertIsNotNone(seen)
        assert seen is not None
        self.assertEqual(jwk_thumbprint(seen), thumb)
        replay, replay_err = verify_dpop_proof(proof, "POST", htu)
        self.assertIsNone(replay)
        self.assertIsNotNone(replay_err)
        assert replay_err is not None
        self.assertIn("jti", replay_err)

        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_jwk = json.loads(RSAAlgorithm.to_jwk(other.public_key()))
        self.assertNotEqual(jwk_thumbprint(other_jwk), thumb)

    def test_client_proof_matches_gateway(self) -> None:
        import os

        os.environ["GATEWAY_HTTP_URL"] = "http://gateway:9090"
        token = "bound-access-token"
        exchange = proof("POST", "/oauth/token")
        seen, err = verify_dpop_proof(exchange, "POST", "http://gateway:9090/oauth/token")
        self.assertIsNone(err)
        self.assertIsNotNone(seen)
        mcp = proof("POST", "/mcp", token)
        mcp_seen, mcp_err = verify_dpop_proof(mcp, "POST", "http://gateway:9090/mcp", token)
        self.assertIsNone(mcp_err)
        self.assertIsNotNone(mcp_seen)

    def test_client_headers_follow_bind_dpop(self) -> None:
        import os

        previous = os.environ.get("BIND_DPOP")
        try:
            os.environ["BIND_DPOP"] = "1"
            self.assertIn("DPoP", exchange_headers())
            bound = mcp_headers("tok", "svid")
            self.assertTrue(bound["Authorization"].startswith("DPoP "))
            self.assertIn("DPoP", bound)
            os.environ["BIND_DPOP"] = "0"
            self.assertEqual(exchange_headers(), {})
            plain = mcp_headers("tok", "svid")
            self.assertEqual(plain["Authorization"], "Bearer tok")
            self.assertNotIn("DPoP", plain)
        finally:
            if previous is None:
                os.environ.pop("BIND_DPOP", None)
            else:
                os.environ["BIND_DPOP"] = previous

    def test_step_up_binds_approval(self) -> None:
        import os

        secret = "unit-test-step-up"
        os.environ["STEP_UP_SECRET"] = secret
        approval_id = "abc123"
        token = mint_step_up("alice", approval_id)
        self.assertIsNone(verify_step_up(token, "alice", approval_id))
        self.assertIsNotNone(verify_step_up(token, "bob", approval_id))
        self.assertIsNotNone(verify_step_up(token, "alice", "other"))
        self.assertIsNotNone(verify_step_up("", "alice", approval_id))


if __name__ == "__main__":
    unittest.main()