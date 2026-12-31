#!/usr/bin/env python3
"""Exchange without a DPoP proof must fail while BIND_DPOP is on."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from urllib import error, request

import jwt

GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
SOCKET = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")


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


def main() -> None:
    now = int(time.time())
    subject = jwt.encode(
        {"sub": "alice", "groups": ["accounts-payable"], "aud": "pay-gateway", "idtyp": "user", "iat": now, "exp": now + 600},
        secret(),
        algorithm="HS256",
    )
    req = request.Request(
        f"{GATEWAY}/oauth/token",
        data=json.dumps({
            "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
            "subject_token": subject,
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "actor_token": svid(),
            "audience": "syndic",
        }).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        request.urlopen(req, timeout=30)
    except error.HTTPError:
        finish(0, "refused exchange without DPoP ok")
    finish(1, "failed exchange should have been refused")


if __name__ == "__main__":
    main()
