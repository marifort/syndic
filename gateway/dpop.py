"""DPoP proof verification (RFC 9449).

BIND_DPOP selects the bound version. When it is on, the gateway requires a
proof at token exchange and again on POST /mcp. When it is off, the exchanged
token is a bearer token.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from typing import Any

import jwt
from jwt.algorithms import RSAAlgorithm

SKEW = 120
JTI_TTL = 300
_seen: dict[str, int] = {}
JTI_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _clean_jwk(jwk: dict) -> dict:
    allowed = {"kty", "n", "e", "crv", "x", "y"}
    return {key: jwk[key] for key in sorted(jwk) if key in allowed and jwk[key] is not None}


def jwk_thumbprint(jwk: dict) -> str:
    """RFC 7638 thumbprint as used in cnf.jkt."""
    canonical = json.dumps(_clean_jwk(jwk), separators=(",", ":"), sort_keys=True)
    digest = hashlib.sha256(canonical.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _ath(access_token: str) -> str:
    digest = hashlib.sha256(access_token.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _normalize_htu(url: str) -> str:
    base = url.split("#", 1)[0]
    return base.split("?", 1)[0]


def _remember_jti(jti: str) -> bool:
    """Return False if this jti was already used (replay)."""
    now = int(time.time())
    old = {key: exp for key, exp in _seen.items() if exp >= now}
    _seen.clear()
    _seen.update(old)
    if jti in _seen:
        return False
    _seen[jti] = now + JTI_TTL
    return True


def verify_dpop_proof(
    proof: str,
    method: str,
    htu: str,
    access_token: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Verify a DPoP proof JWT. Returns the public JWK from the proof header."""
    if not proof or not proof.strip():
        return None, "DPoP proof is required"
    try:
        header = jwt.get_unverified_header(proof)
    except jwt.PyJWTError:
        return None, "DPoP proof is not a JWT"
    typ = str(header.get("typ") or "").lower()
    if typ != "dpop+jwt":
        return None, "DPoP proof typ must be dpop+jwt"
    jwk = header.get("jwk")
    if not isinstance(jwk, dict) or not jwk.get("kty"):
        return None, "DPoP proof must carry a jwk header"
    alg = str(header.get("alg") or "")
    if alg not in {"RS256", "ES256"}:
        return None, "DPoP proof algorithm is not supported"
    try:
        public = RSAAlgorithm.from_jwk(json.dumps(jwk)) if alg == "RS256" else None
        if public is None:
            return None, "only RS256 DPoP proofs are supported in the lab example"
        claims = jwt.decode(
            proof,
            public,
            algorithms=[alg],
            options={"require": ["jti", "htm", "htu", "iat"]},
        )
    except jwt.PyJWTError:
        return None, "DPoP proof signature is invalid"
    jti = str(claims.get("jti") or "")
    if not JTI_RE.match(jti):
        return None, "DPoP proof jti is invalid"
    if not _remember_jti(jti):
        return None, "DPoP proof jti was already used"
    now = int(time.time())
    iat = int(claims.get("iat") or 0)
    if abs(now - iat) > SKEW:
        return None, "DPoP proof iat is outside the allowed window"
    if str(claims.get("htm") or "").upper() != method.upper():
        return None, "DPoP proof htm does not match the request"
    if _normalize_htu(str(claims.get("htu") or "")) != _normalize_htu(htu):
        return None, "DPoP proof htu does not match the request"
    if access_token:
        ath = claims.get("ath")
        if ath != _ath(access_token):
            return None, "DPoP proof ath does not match the access token"
    elif claims.get("ath"):
        return None, "DPoP proof ath must not be set without an access token"
    return jwk, None