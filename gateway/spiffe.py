"""Fetch and verify a SPIRE JWT-SVID."""
from __future__ import annotations

import json
import os
import subprocess

SOCKET = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")


def fetch_svid(audience: str, socket: str | None = None) -> tuple[str, str]:
    path = socket or os.environ.get("SPIRE_SOCKET", SOCKET)
    proc = subprocess.run(
        ["spire-agent", "api", "fetch", "jwt", "-audience", audience, "-socketPath", path, "-output", "json"],
        check=False, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "workload api failed").strip()
        raise RuntimeError(detail)
    doc = json.loads(proc.stdout)
    parts = doc if isinstance(doc, list) else [doc]
    for part in parts:
        if not isinstance(part, dict):
            continue
        if isinstance(part.get("svid"), str):
            return part.get("spiffe_id", ""), part["svid"]
        items = part.get("svids")
        if isinstance(items, list) and items:
            token = items[0].get("svid") or items[0].get("token")
            if token:
                return items[0].get("spiffe_id", ""), token
    raise RuntimeError("could not read an SVID")


def verify_workload(token: str, keys: dict, audience: str, trust_domain: str) -> tuple[str | None, str | None]:
    import jwt

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        return None, f"malformed workload token: {exc}"
    kid = header.get("kid")
    if kid not in keys:
        return None, f"unknown signing key {kid!r}"
    try:
        claims = jwt.decode(
            token, key=keys[kid], algorithms=["ES256", "ES384", "RS256", "PS256"],
            audience=audience, options={"require": ["sub", "aud", "exp"]},
        )
    except jwt.InvalidAudienceError:
        unverified = jwt.decode(token, options={"verify_signature": False})
        return unverified.get("sub"), f"audience {unverified.get('aud')} is not {audience!r}"
    except jwt.ExpiredSignatureError:
        return None, "workload token expired"
    except jwt.PyJWTError as exc:
        return None, f"invalid workload token: {exc}"
    sub = str(claims["sub"])
    if not sub.startswith(f"spiffe://{trust_domain}/"):
        return sub, f"{sub} is outside trust domain {trust_domain}"
    return sub, None
