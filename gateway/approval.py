"""Human approval for a connector write.

A read can finish on the exchanged token. A write waits. The pending record
binds the person, the current actor, the tool, and a digest of the coerced
fields. Approval is single use and expires. The model never sees the
approval id as a way to skip the person.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

TTL = 120
_lock = threading.Lock()


def store_path() -> Path:
    return Path(os.environ.get("APPROVAL_PATH", "/opt/app/state/approvals.json"))


def digest_of(tool: str, values: dict) -> str:
    payload = json.dumps({"tool": tool, "values": values}, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def open_approval(person: str, actor: str, tool: str, values: dict, jti: str) -> dict:
    now = int(time.time())
    record = {
        "id": secrets.token_urlsafe(18),
        "person": person,
        "actor": actor,
        "tool": tool,
        "digest": digest_of(tool, values),
        "values": values,
        "jti": jti,
        "created": now,
        "expires": now + TTL,
        "used": False,
        "denied": False,
    }
    with _lock:
        store = _load()
        store[record["id"]] = record
        _save(store)
    return {
        "approval_id": record["id"],
        "expires_in": TTL,
        "digest": record["digest"],
        "tool": tool,
        "values": values,
    }


def take_approval(approval_id: str, person: str, actor: str, tool: str, values: dict, jti: str) -> str | None:
    if not approval_id:
        return "approval is required"
    with _lock:
        store = _load()
        record = store.get(approval_id)
        if record is None:
            return "approval is unknown"
        if record.get("denied"):
            return "approval was denied"
        if record.get("used"):
            return "approval was already used"
        if int(record.get("expires") or 0) < int(time.time()):
            return "approval expired"
        if record.get("person") != person or record.get("actor") != actor or record.get("tool") != tool:
            return "approval does not match this call"
        if record.get("jti") != jti:
            return "approval does not match this token"
        if record.get("digest") != digest_of(tool, values):
            return "approval does not match these fields"
        record["used"] = True
        store[approval_id] = record
        _save(store)
    return None


def deny_approval(approval_id: str, person: str, actor: str) -> str | None:
    if not approval_id:
        return "approval is required"
    with _lock:
        store = _load()
        record = store.get(approval_id)
        if record is None:
            return "approval is unknown"
        if record.get("used") or record.get("denied"):
            return "approval was already used"
        if record.get("person") != person or record.get("actor") != actor:
            return "approval does not match this call"
        record["denied"] = True
        record["used"] = True
        store[approval_id] = record
        _save(store)
    return None


def _load() -> dict:
    path = store_path()
    if not path.exists():
        return {}
    try:
        document = json.loads(path.read_text() or "{}")
    except json.JSONDecodeError:
        return {}
    return document if isinstance(document, dict) else {}


def _save(store: dict) -> None:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, default=str))
    try:
        path.chmod(0o600)
    except OSError:
        pass
