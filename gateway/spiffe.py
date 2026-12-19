"""Fetch a SPIRE JWT-SVID, and verify the caller's workload token.

The lab token is a SPIFFE JWT. A deployment may also present a projected
Kubernetes service-account token. HMAC and alg none are refused on both.
"""
from __future__ import annotations

import json
import os
import re
import subprocess

import jwt

from gateway.tokens import JwksCache, StaticKeys

SOCKET = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")
WORKLOAD_ALGS = ["ES256", "ES384", "RS256", "PS256"]
SA_SUBJECT = re.compile(r"^system:serviceaccount:[a-z0-9]([-a-z0-9]*[a-z0-9])?:[a-z0-9]([-a-z0-9]*[a-z0-9])?$")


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


def verify_caller(
    token: str,
    keys: dict,
    audience: str,
    trust_domain: str,
    *,
    sa_issuer: str = "",
    sa_keys: JwksCache | StaticKeys | None = None,
) -> tuple[str | None, str | None]:
    """The agent's workload token. SPIFFE, or a projected service-account JWT."""
    header, err = _header(token)
    if err or header is None:
        return None, err or "malformed workload token"
    try:
        subject = str(jwt.decode(token, options={"verify_signature": False}).get("sub") or "")
    except jwt.PyJWTError as exc:
        return None, f"malformed workload token: {exc}"
    if subject.startswith("system:serviceaccount:"):
        return verify_service_account(token, header, audience, sa_issuer, sa_keys)
    return verify_workload(token, keys, audience, trust_domain, header=header)


def verify_workload(
    token: str,
    keys: dict,
    audience: str,
    trust_domain: str,
    *,
    header: dict | None = None,
) -> tuple[str | None, str | None]:
    if header is None:
        header, err = _header(token)
        if err or header is None:
            return None, err or "malformed workload token"
    refused = _refused_alg(header)
    if refused:
        return None, refused
    kid = header.get("kid")
    if kid not in keys:
        return None, f"unknown signing key {kid!r}"
    try:
        claims = jwt.decode(
            token, key=keys[kid], algorithms=WORKLOAD_ALGS,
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


def verify_service_account(
    token: str,
    header: dict,
    audience: str,
    issuer: str,
    keys: JwksCache | StaticKeys | None,
) -> tuple[str | None, str | None]:
    refused = _refused_alg(header)
    if refused:
        return None, refused
    if not issuer:
        return None, "service account issuer is not configured"
    if keys is None:
        return None, "service account keys are not configured"
    kid = header.get("kid")
    if kid is not None:
        kid = str(kid)
    try:
        key = keys.key_for(kid)
        if key is None:
            keys.refresh()
            key = keys.key_for(kid)
    except RuntimeError:
        return None, "service account keys are unavailable"
    if key is None:
        return None, f"unknown signing key {kid!r}"
    try:
        claims = jwt.decode(
            token, key=key.key, algorithms=WORKLOAD_ALGS,
            audience=audience, issuer=issuer, options={"require": ["sub", "aud", "exp", "iss"]},
        )
    except jwt.InvalidIssuerError:
        unverified = jwt.decode(token, options={"verify_signature": False})
        return None, f"issuer {unverified.get('iss')} is not {issuer!r}"
    except jwt.InvalidAudienceError:
        unverified = jwt.decode(token, options={"verify_signature": False})
        return None, f"audience {unverified.get('aud')} is not {audience!r}"
    except jwt.ExpiredSignatureError:
        return None, "workload token expired"
    except jwt.PyJWTError as exc:
        return None, f"invalid workload token: {exc}"
    sub = str(claims["sub"])
    if SA_SUBJECT.fullmatch(sub) is None:
        return None, "service account subject is not namespace and name"
    return sub, None


def _header(token: str) -> tuple[dict | None, str | None]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        return None, f"malformed workload token: {exc}"
    if not isinstance(header, dict):
        return None, "malformed workload token"
    return header, None


def _refused_alg(header: dict) -> str | None:
    alg = str(header.get("alg") or "")
    if alg.strip().lower() == "none":
        return "alg none is refused"
    if alg.upper() in {"HS256", "HS384", "HS512"}:
        return "HMAC is refused"
    if alg not in WORKLOAD_ALGS:
        return "invalid workload token"
    return None
