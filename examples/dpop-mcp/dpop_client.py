#!/usr/bin/env python3
"""DPoP-bound token exchange and MCP tool call for the binding example."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib import error, request

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

ROOT = Path(os.environ.get("SYNDIC_ROOT", "/opt/app"))
GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
SOCKET = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RESOURCE_AUDIENCE = os.environ.get("RESOURCE_AUDIENCE", "syndic")
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
HTTP_URL = os.environ.get("GATEWAY_HTTP_URL", f"{GATEWAY}").rstrip("/")


def finish(code: int, label: str) -> None:
    print(f"RESULT {label}", flush=True)
    raise SystemExit(code)


def load_secret() -> str:
    secret = os.environ.get("IDP_JWT_SECRET", "").strip()
    if secret:
        return secret
    env = ROOT / "conf" / "demo" / "gateway.env"
    if env.is_file():
        for line in env.read_text().splitlines():
            if line.startswith("IDP_JWT_SECRET="):
                return line.split("=", 1)[1].strip()
    finish(2, "error missing IDP_JWT_SECRET")


def person_token(secret: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": "alice", "groups": ["accounts-payable"], "aud": GATEWAY_AUDIENCE, "idtyp": "user", "iat": now, "exp": now + 600},
        secret,
        algorithm="HS256",
    )


def fetch_svid() -> str:
    proc = subprocess.run(
        ["spire-agent", "api", "fetch", "jwt", "-audience", GATEWAY_AUDIENCE, "-socketPath", SOCKET, "-output", "json"],
        check=False, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        finish(2, "error workload token")
    doc = json.loads(proc.stdout)
    for part in doc if isinstance(doc, list) else [doc]:
        items = part.get("svids") if isinstance(part, dict) else None
        if isinstance(items, list) and items:
            return items[0].get("svid") or items[0].get("token") or ""
    finish(2, "error workload token")


def dpop_proof(private_key, method: str, htu: str, access_token: str | None) -> str:
    public = private_key.public_key()
    jwk = json.loads(RSAAlgorithm.to_jwk(public))
    now = int(time.time())
    claims = {"jti": uuid.uuid4().hex, "htm": method.upper(), "htu": htu, "iat": now}
    if access_token:
        import hashlib
        import base64

        digest = hashlib.sha256(access_token.encode()).digest()
        claims["ath"] = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"typ": "dpop+jwt", "jwk": jwk, "alg": "RS256"},
    )


def post(url: str, payload: dict, headers: dict) -> tuple[int, dict]:
    merged = {"Content-Type": "application/json"}
    merged.update(headers)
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
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    secret = load_secret()
    subject = person_token(secret)
    actor = fetch_svid()
    exchange_url = f"{GATEWAY}/oauth/token"
    htu_exchange = f"{HTTP_URL}/oauth/token"
    proof = dpop_proof(private, "POST", htu_exchange, None)
    status, body = post(
        exchange_url,
        {
            "grant_type": TOKEN_EXCHANGE,
            "subject_token": subject,
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "actor_token": actor,
            "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "audience": RESOURCE_AUDIENCE,
        },
        {"DPoP": proof},
    )
    if status != 200:
        finish(3, f"refused exchange {body.get('error_description', body)}")
    token = str(body.get("access_token") or "")
    if body.get("token_type") != "DPoP":
        finish(2, "error exchange did not return DPoP token type")
    mcp_url = f"{GATEWAY}/mcp"
    htu_mcp = f"{HTTP_URL}/mcp"
    mcp_proof = dpop_proof(private, "POST", htu_mcp, token)
    status, doc = post(
        mcp_url,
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
            "DPoP": mcp_proof,
            "X-Workload-SVID": actor if actor else fetch_svid(),
        },
    )
    if status != 200:
        finish(3, f"refused mcp {doc.get('error', doc)}")
    raw = doc.get("result") or {}
    text = (raw.get("content") or [{}])[0].get("text", "")
    try:
        result = json.loads(text) if text else raw
    except json.JSONDecodeError:
        result = {"text": text}
    headline = str(result.get("headline") or result.get("authorization") or "")
    if "4411" not in headline and "Pay invoice" not in str(result):
        finish(2, f"error unexpected tool result {result!r}")
    finish(0, "allow Pay invoice 4411 DPoP bound")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        finish(2, f"error {exc}")