#!/usr/bin/env python3
"""Record write with step-up binding on approval."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import jwt

from gateway.dpop_client import exchange_headers, mcp_headers

ROOT = Path(os.environ.get("SYNDIC_ROOT", "/opt/app"))
GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
STEP_UP = os.environ.get("STEP_UP_URL", "http://mock-stepup:8791/step-up").rstrip("/")
SOCKET = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RESOURCE_AUDIENCE = os.environ.get("RESOURCE_AUDIENCE", "syndic")
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"


def finish(code: int, label: str) -> None:
    print(f"RESULT {label}", flush=True)
    raise SystemExit(code)


def secret() -> str:
    found = os.environ.get("IDP_JWT_SECRET", "").strip()
    if found:
        return found
    env = ROOT / "conf" / "demo" / "gateway.env"
    if env.is_file():
        for line in env.read_text().splitlines():
            if line.startswith("IDP_JWT_SECRET="):
                return line.split("=", 1)[1].strip()
    finish(2, "error missing HMAC secret")


def svid() -> str:
    proc = subprocess.run(
        ["spire-agent", "api", "fetch", "jwt", "-audience", GATEWAY_AUDIENCE, "-socketPath", SOCKET, "-output", "json"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        finish(2, "error workload token")
    doc = json.loads(proc.stdout)
    for part in doc if isinstance(doc, list) else [doc]:
        items = part.get("svids") if isinstance(part, dict) else None
        if isinstance(items, list) and items:
            token = items[0].get("svid") or items[0].get("token")
            if token:
                return token
    finish(2, "error workload token")


def post(url: str, payload: dict, headers: dict) -> tuple[int, dict]:
    merged = {"Content-Type": "application/json", **headers}
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=merged)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.status, json.loads(resp.read().decode() or "{}")


def exchange(subject: str, actor: str) -> str:
    status, body = post(
        f"{GATEWAY}/oauth/token",
        {
            "grant_type": TOKEN_EXCHANGE,
            "subject_token": subject,
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "actor_token": actor,
            "audience": RESOURCE_AUDIENCE,
        },
        exchange_headers(),
    )
    if status != 200:
        finish(3, f"refused exchange {body}")
    return str(body["access_token"])


def parse_tool_result(doc: dict) -> dict:
    result = doc.get("result") or {}
    if result.get("isError"):
        message = (result.get("content") or [{}])[0].get("text", "tool error")
        finish(3, f"refused tool {message}")
    for item in result.get("content") or []:
        if item.get("type") == "text":
            try:
                return json.loads(item["text"])
            except json.JSONDecodeError:
                return {"text": item["text"]}
    return result


def mcp_call(token: str, actor: str, arguments: dict) -> dict:
    status, doc = post(
        f"{GATEWAY}/mcp",
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "record_invoice", "arguments": arguments}},
        mcp_headers(token, actor),
    )
    if status != 200:
        finish(3, f"refused mcp {doc}")
    err = (doc.get("error") or {}).get("message")
    if err:
        finish(3, f"refused tool {err}")
    return parse_tool_result(doc)


def fetch_step_up(person: str, approval_id: str) -> str:
    status, body = post(f"{STEP_UP}", {"person": person, "approval_id": approval_id}, {})
    if status != 200:
        finish(2, f"error step-up mock {body}")
    return str(body["step_up_token"])


def main() -> None:
    now = int(time.time())
    sub = jwt.encode(
        {"sub": "alice", "groups": ["accounts-payable"], "aud": GATEWAY_AUDIENCE, "idtyp": "user", "iat": now, "exp": now + 600},
        secret(),
        algorithm="HS256",
    )
    actor = svid()
    token = exchange(sub, actor)
    invoice_id = 4600 + (int(time.time()) % 200)
    pending_args = {
        "invoice_id": invoice_id,
        "vendor": "northwind",
        "amount": 640,
        "po_id": 900,
    }
    pending = mcp_call(token, actor, pending_args)
    if not pending.get("pending"):
        finish(2, "error expected pending write")
    approval_id = str(pending.get("approval_id") or "")
    step = fetch_step_up("alice", approval_id)
    approved_args = dict(pending_args)
    approved_args["approval_id"] = approval_id
    approved_args["step_up_token"] = step
    recorded = mcp_call(token, actor, approved_args)
    if not recorded.get("recorded"):
        finish(2, f"error record failed {recorded}")
    finish(0, "allow invoice recorded with step-up")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        finish(2, f"error {exc}")