#!/usr/bin/env python3
"""A step-up token for another person or another approval id must fail."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import jwt

from gateway.dpop_client import exchange_headers, mcp_headers

GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
STEP_UP = os.environ.get("STEP_UP_URL", "http://mock-stepup:8791/step-up").rstrip("/")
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


def post(url: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
    merged = {"Content-Type": "application/json"}
    merged.update(headers or {})
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=merged)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def parse(doc: dict) -> tuple[dict | None, str]:
    result = doc.get("result") or {}
    text = (result.get("content") or [{}])[0].get("text", "")
    if result.get("isError"):
        return None, text or "tool error"
    try:
        return json.loads(text), ""
    except json.JSONDecodeError:
        return {"text": text}, ""


def mcp(token: str, actor: str, arguments: dict) -> tuple[dict | None, str]:
    status, doc = post(
        f"{GATEWAY}/mcp",
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "record_invoice", "arguments": arguments}},
        mcp_headers(token, actor),
    )
    if status != 200:
        return None, str(doc)
    return parse(doc)


def pending(token: str, actor: str, invoice_id: int) -> str:
    body, err = mcp(token, actor, {
        "invoice_id": invoice_id,
        "vendor": "northwind",
        "amount": 640,
        "po_id": 900,
    })
    if err or not body or not body.get("pending"):
        finish(2, f"error expected pending write {err or body}")
    return str(body["approval_id"])


def refused(token: str, actor: str, invoice_id: int, approval_id: str, step_up: str, needle: str) -> None:
    body, err = mcp(token, actor, {
        "invoice_id": invoice_id,
        "vendor": "northwind",
        "amount": 640,
        "po_id": 900,
        "approval_id": approval_id,
        "step_up_token": step_up,
    })
    if body and body.get("recorded"):
        finish(1, "failed wrong step-up should have been refused")
    if needle not in err.lower() and "step-up" not in err.lower():
        finish(1, f"unexpected refusal {err}")


def main() -> None:
    now = int(time.time())
    subject = jwt.encode(
        {"sub": "alice", "groups": ["accounts-payable"], "aud": "pay-gateway", "idtyp": "user", "iat": now, "exp": now + 600},
        secret(),
        algorithm="HS256",
    )
    actor = svid()
    status, exchanged = post(
        f"{GATEWAY}/oauth/token",
        {
            "grant_type": TOKEN_EXCHANGE,
            "subject_token": subject,
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "actor_token": actor,
            "audience": "syndic",
        },
        exchange_headers(),
    )
    if status != 200:
        finish(2, f"error exchange {exchanged}")
    token = str(exchanged["access_token"])
    invoice_a = 4700 + (int(time.time()) % 80)
    invoice_b = invoice_a + 1
    approval_a = pending(token, actor, invoice_a)
    approval_b = pending(token, actor, invoice_b)
    _, wrong_person = post(STEP_UP, {"person": "bob", "approval_id": approval_a})
    refused(token, actor, invoice_a, approval_a, str(wrong_person.get("step_up_token") or ""), "person")
    _, wrong_approval = post(STEP_UP, {"person": "alice", "approval_id": approval_b})
    refused(token, actor, invoice_a, approval_a, str(wrong_approval.get("step_up_token") or ""), "approval")
    finish(0, "refused step-up for another person or approval ok")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        finish(2, f"error {exc}")
