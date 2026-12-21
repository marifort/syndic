"""One write per exchanged token.

Reads may reuse the two-minute on-behalf-of token. A write records the
token id. The same id presented again is a replay and is refused.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

_lock = threading.Lock()


def store_path() -> Path:
    return Path(os.environ.get("WRITE_JTI_PATH", "/opt/app/state/used_writes.json"))


def consume_write(jti: str) -> str | None:
    if not jti:
        return "write token has no id"
    with _lock:
        used = _load()
        if jti in used:
            return "this write token was already used"
        used.append(jti)
        _save(used)
    return None


def write_seen(jti: str) -> bool:
    if not jti:
        return False
    with _lock:
        return jti in _load()


def _load() -> list[str]:
    path = store_path()
    if not path.exists():
        return []
    try:
        document = json.loads(path.read_text() or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(document, list):
        return []
    return [str(item) for item in document if item]


def _save(used: list[str]) -> None:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(used))
    try:
        path.chmod(0o600)
    except OSError:
        pass
