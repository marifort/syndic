#!/usr/bin/env python3
"""A DPoP-bound token must refuse a proof signed by a different key."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from urllib import error, request

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
HTTP_URL = os.environ.get("GATEWAY_HTTP_URL", GATEWAY).rstrip("/")
SOCKET = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"


def finish(code: int, label: str) -> None:
    print(f"RESULT {label}", flush=True)
    raise SystemExit(code)


def secret() -> str:
    found = os.environ.get("IDP_JWT_SECRET", "").strip()
    if found:
        return found
    finish(2, "error missing IDP_JWT_SECRET")


def svid() -> str:
    proc = subprocess.run(
        ["spire-agent", "api", "fetch", "jwt", "-audience", "pay-gateway", "-socketPath", SOCKET, "-output", "json"],
        capture_output=True, text=True,
    )
    doc = json.loads(proc.stdout)
    for part in doc if isinstance(doc, list) else [doc]:
        items = part.get("svids") if isinstance(part, dict) else None
        if isinstance(items, list) and items:
            token = items[0].get("svid") or items[0].get("token")
            if token:
                return token
    finish(2, "error workload token")


def dpop_proof(private_key, method: str, htu: str, access_token: str | None) -> str:
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    claims = {"jti": uuid.uuid4().hex, "htm": method.upper(), "htu": htu, "iat": int(time.time())}
    if access_token:
        digest = hashlib.sha256(access_token.encode()).digest()
        import base64
        claims["ath"] = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"typ": "dpop+jwt", "jwk": jwk, "alg": "RS256"},
    )


def post(url: str, payload: dict, headers: dict) -> tuple[int, dict]:
    merged = {"Content-Type": "application/json", **headers}
    req = request.Request(url, data=json.dumps(payload).encode(), headers=merged)
    try:
        with request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body or "{}")
        except json.JSONDecodeError:
            return exc.code, {"error_description": body[:200]}


def main() -> None:
    bound = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    subject = jwt.encode(
        {"sub": "alice", "groups": ["accounts-payable"], "aud": "pay-gateway", "idtyp": "user", "iat": now, "exp": now + 600},
        secret(),
        algorithm="HS256",
    )
    actor = svid()
    status, body = post(
        f"{GATEWAY}/oauth/token",
        {
            "grant_type": TOKEN_EXCHANGE,
            "subject_token": subject,
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "actor_token": actor,
            "audience": "syndic",
        },
        {"DPoP": dpop_proof(bound, "POST", f"{HTTP_URL}/oauth/token", None)},
    )
    if status != 200:
        finish(2, f"error exchange {body}")
    token = str(body.get("access_token") or "")
    status, doc = post(
        f"{GATEWAY}/mcp",
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "match_invoice",
                "arguments": {"where": [
                    {"column": "vendor", "op": "contains", "value": "northwind"},
                    {"column": "amount", "op": "eq", "value": 9800},
                ]},
            },
        },
        {
            "Authorization": f"DPoP {token}",
            "DPoP": dpop_proof(other, "POST", f"{HTTP_URL}/mcp", token),
            "X-Workload-SVID": actor,
        },
    )
    message = ""
    if isinstance(doc.get("error"), dict):
        message = str(doc["error"].get("message") or "")
    if status == 200 and not (doc.get("result") or {}).get("isError"):
        finish(1, "failed wrong DPoP key should have been refused")
    if "does not match the token" not in message and "DPoP" not in message:
        finish(1, f"unexpected refusal {message or doc}")
    finish(0, "refused mcp with a different DPoP key ok")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        finish(2, f"error {exc}")
