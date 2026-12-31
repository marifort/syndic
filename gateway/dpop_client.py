"""RSA DPoP proofs for lab callers (RFC 9449).

Each process keeps one key. The private half never leaves this process.
The gateway binds the exchanged token to the public thumbprint.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import uuid
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

_KEY: Any = None


def bind_dpop() -> bool:
    return os.environ.get("BIND_DPOP", "").strip().lower() in {"1", "true", "yes", "required"}


def private_key() -> Any:
    global _KEY
    if _KEY is None:
        _KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return _KEY


def http_base() -> str:
    return (
        os.environ.get("GATEWAY_HTTP_URL")
        or os.environ.get("GATEWAY_URL")
        or "http://gateway:9090"
    ).rstrip("/")


def proof(method: str, path: str, access_token: str | None = None, key: Any = None) -> str:
    private = key if key is not None else private_key()
    jwk = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
    claims: dict[str, Any] = {
        "jti": uuid.uuid4().hex,
        "htm": method.upper(),
        "htu": f"{http_base()}{path}",
        "iat": int(time.time()),
    }
    if access_token:
        digest = hashlib.sha256(access_token.encode()).digest()
        claims["ath"] = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return jwt.encode(
        claims,
        private,
        algorithm="RS256",
        headers={"typ": "dpop+jwt", "jwk": jwk, "alg": "RS256"},
    )


def exchange_headers() -> dict[str, str]:
    if not bind_dpop():
        return {}
    return {"DPoP": proof("POST", "/oauth/token")}


def mcp_headers(token: str, svid: str) -> dict[str, str]:
    if not bind_dpop():
        return {
            "Authorization": f"Bearer {token}",
            "X-Workload-SVID": svid,
        }
    return {
        "Authorization": f"DPoP {token}",
        "DPoP": proof("POST", "/mcp", token),
        "X-Workload-SVID": svid,
    }


def mcp_door_detail(tool: str, audience: str = "syndic") -> str:
    if bind_dpop():
        return (
            f"{tool} on the resource door POST /mcp. DPoP token audience {audience}. "
            "Workload JWT matched act."
        )
    return (
        f"{tool} on the resource door POST /mcp. Token audience {audience}. "
        "Workload JWT matched act."
    )
