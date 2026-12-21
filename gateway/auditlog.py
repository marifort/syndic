"""Signed audit lines. Each line holds a hash of the line before it.

The gateway writes this file. A person who can change a line cannot keep
the signature or the chain. GET /audit/jwks is the public key.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from gateway.tokens import ensure_signing_key, public_jwk

AUDIT_KID = "syndic-audit"
AUDIT_ALG = "RS256"
_lock = threading.Lock()
_private = None
_jwk: dict = {}


def load_audit_key(path: Path) -> dict:
    """Load or create the audit signing key. Returns the public JWK."""
    global _private, _jwk
    private, _obo_shaped = ensure_signing_key(path)
    _private = private
    _jwk = public_jwk(private.public_key())
    _jwk["kid"] = AUDIT_KID
    return dict(_jwk)


def public_audit_jwk() -> dict:
    return dict(_jwk)


def _canonical(record: dict) -> bytes:
    body = {key: value for key, value in record.items() if key != "sig"}
    return json.dumps(body, default=str, separators=(",", ":"), sort_keys=True).encode()


def _prev_hash(path: Path) -> str:
    if not path.exists():
        return ""
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    if not lines:
        return ""
    return hashlib.sha256(lines[-1].encode()).hexdigest()


def sign_record(record: dict, path: Path) -> dict:
    """Return the record with prev, kid, alg, and sig."""
    if _private is None:
        raise RuntimeError("audit signing key is not loaded")
    signed = dict(record)
    signed["prev"] = _prev_hash(path)
    signed["kid"] = AUDIT_KID
    signed["alg"] = AUDIT_ALG
    signed["sig"] = jwt.api_jws.encode(_canonical(signed), _private, algorithm=AUDIT_ALG, headers={"kid": AUDIT_KID})
    return signed


def append_signed(path: Path, record: dict) -> dict:
    """Append one signed line. The previous-line hash is taken under a lock."""
    with _lock:
        signed = sign_record(record, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.write(json.dumps(signed, default=str) + "\n")
        return signed


def verify_line(line: str, public_key) -> tuple[dict | None, str | None]:
    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        return None, "audit line is not json"
    if not isinstance(record, dict):
        return None, "audit line is not an object"
    if record.get("alg") != AUDIT_ALG or record.get("kid") != AUDIT_KID:
        return None, "audit line is unsigned"
    sig = record.get("sig")
    if not isinstance(sig, str) or not sig:
        return None, "audit line is unsigned"
    try:
        payload = jwt.api_jws.decode(sig, public_key, algorithms=[AUDIT_ALG])
    except jwt.PyJWTError:
        return None, "audit signature is refused"
    if payload != _canonical(record):
        return None, "audit signature does not match the line"
    return record, None


def verify_file(path: Path, public_key) -> str | None:
    """None when every signed line verifies and the hash chain holds."""
    if not path.exists():
        return None
    previous = ""
    started = False
    for raw in path.read_text().splitlines():
        if not raw.strip():
            continue
        record, err = verify_line(raw, public_key)
        if err or record is None:
            # Older lab lines may still be unsigned. The chain starts at the
            # first signed line; an unsigned line after that is refused.
            if err == "audit line is unsigned" and not started:
                previous = hashlib.sha256(raw.encode()).hexdigest()
                continue
            return err
        started = True
        if record.get("prev") != previous:
            return "audit hash chain is broken"
        previous = hashlib.sha256(raw.encode()).hexdigest()
    return None


def generate_audit_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)
