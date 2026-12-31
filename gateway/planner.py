"""Planner agent for the lab chain.

This process is a second workload. It exchanges the person's token with its
own SPIFFE JWT and returns that hop-1 token. It does not call ledger tools.
The AP agent re-exchanges the hop-1 token and then calls the gateway.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import error, request

from gateway.dpop_client import exchange_headers
from gateway.spiffe import fetch_svid
from gateway.tokens import TOKEN_EXCHANGE

GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RESOURCE_AUDIENCE = os.environ.get("RESOURCE_AUDIENCE", "syndic")
PORT = int(os.environ.get("PLANNER_PORT", "8786"))


def post_json(url: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
    body = json.dumps(payload).encode()
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    req = request.Request(url, data=body, headers=merged)
    try:
        with request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            document = json.loads(raw or "{}")
        except json.JSONDecodeError:
            document = {"error": raw or f"http {exc.code}"}
        return exc.code, document if isinstance(document, dict) else {"error": raw}


def delegate(subject_token: str) -> tuple[int, dict]:
    spiffe_id, svid = fetch_svid(GATEWAY_AUDIENCE)
    status, body = post_json(f"{GATEWAY}/oauth/token", {
        "grant_type": TOKEN_EXCHANGE,
        "subject_token": subject_token,
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "actor_token": svid,
        "actor_token_type": "urn:ietf:params:oauth:token-type:jwt",
        "audience": RESOURCE_AUDIENCE,
    }, exchange_headers())
    body = dict(body)
    body["actor"] = spiffe_id
    return status, body


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} {fmt % args}", flush=True)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send(200, {"status": "ok", "agent": "planner-agent"})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/delegate":
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length).decode() or "{}")
        except json.JSONDecodeError:
            self._send(400, {"error": "body is not json"})
            return
        token = str(payload.get("subject_token") or "")
        if not token:
            self._send(400, {"error": "subject_token is required"})
            return
        try:
            status, body = delegate(token)
        except Exception as exc:  # noqa: BLE001
            self._send(500, {"error": str(exc)})
            return
        self._send(status, body)

    def _send(self, status: int, body: dict) -> None:
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"planner-agent on {PORT}", flush=True)
    server.serve_forever()
