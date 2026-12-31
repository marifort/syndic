#!/usr/bin/env python3
"""Stand-in for an IdP step-up endpoint (RFC 9470-shaped)."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from gateway.stepup import mint_step_up

SECRET = os.environ.get("STEP_UP_SECRET", "lab-step-up-secret")
PORT = int(os.environ.get("STEP_UP_PORT", "8791"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"step-up {fmt % args}", flush=True)

    def do_GET(self) -> None:  # noqa: N802
        self._json(200, {"status": "ok"})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length).decode() or "{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "body is not json"})
            return
        person = str(payload.get("person") or "").strip()
        approval_id = str(payload.get("approval_id") or "").strip()
        if not person or not approval_id:
            self._json(400, {"error": "person and approval_id are required"})
            return
        token = mint_step_up(person, approval_id, SECRET)
        self._json(200, {"step_up_token": token})

    def _json(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"step-up mock on {PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()