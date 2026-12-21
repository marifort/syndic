"""The tuple file and the checks a publish has to pass.

The file is the copy that survives a new OpenFGA store. The live store is what
the next check reads.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

RELATIONS = {
    "member": ("user", "group"),
    "allowed_group": ("group", "tool"),
    "executor": ("agent", "tool"),
    "reader_group": ("group", "corpus"),
    "reader_agent": ("agent", "corpus"),
}

EXPECT = [
    ("user:alice", "asker", "tool:console", True),
    ("user:bob", "asker", "tool:console", False),
    ("user:auditor", "asker", "tool:console", True),
    ("user:alice", "asker", "tool:match_invoice", True),
    ("user:bob", "asker", "tool:match_invoice", False),
    ("user:alice", "asker", "tool:record_invoice", True),
    ("user:bob", "asker", "tool:record_invoice", False),
    ("agent:ap-agent", "executor", "tool:record_invoice", True),
    ("user:auditor", "asker", "tool:match_invoice", False),
    ("agent:ap-agent", "executor", "tool:match_invoice", True),
    ("agent:notes-bot", "executor", "tool:match_invoice", False),
    ("agent:notes-bot", "executor", "tool:console", False),
    ("agent:planner-agent", "executor", "tool:console", True),
    ("agent:planner-agent", "executor", "tool:match_invoice", False),
    ("agent:planner-agent", "executor", "tool:record_invoice", False),
    ("user:alice", "asker", "tool:match_receipt", True),
    ("user:bob", "asker", "tool:match_receipt", False),
    ("agent:ap-agent", "executor", "tool:match_receipt", True),
    ("agent:notes-bot", "executor", "tool:match_receipt", False),
    ("user:alice", "reader", "corpus:ap", True),
    ("user:alice", "reader", "corpus:payroll", False),
    ("agent:ap-agent", "reader_agent", "corpus:payroll", False),
    ("user:auditor", "asker", "tool:decision-log", True),
    ("user:alice", "asker", "tool:decision-log", False),
]


def policy_root() -> Path:
    override = os.environ.get("POLICY_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "policy"


def tuples_path() -> Path:
    override = os.environ.get("TUPLES_PATH")
    if override:
        return Path(override)
    return policy_root() / "tuples.yaml"


def users_path() -> Path:
    override = os.environ.get("USERS_PATH")
    if override:
        return Path(override)
    return policy_root() / "users.yaml"


NAME = re.compile(r"^[a-z][a-z0-9._-]{0,63}$")


def load_tuples(path: Path | None = None) -> list[tuple[str, str, str]]:
    source = path or tuples_path()
    if not source.exists():
        raise FileNotFoundError(f"no tuples at {source}")
    found = _parse_tuples(source.read_text(), source.name)
    error = validate_tuples(found)
    if error:
        raise ValueError(error)
    return found


def save_tuples(tuples: list[tuple[str, str, str]], path: Path | None = None) -> None:
    target = path or tuples_path()
    lines = []
    for user, relation, obj in tuples:
        lines.append(f"- user: {user}")
        lines.append(f"  relation: {relation}")
        lines.append(f"  object: {obj}")
    write_text(target, "\n".join(lines) + "\n")


def _parse_tuples(text: str, name: str) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    current: dict[str, str] = {}

    def finish() -> None:
        if not current:
            return
        if set(current) != {"user", "relation", "object"}:
            raise ValueError(f"{name} has a tuple that is not a record")
        found.append((current["user"], current["relation"], current["object"]))
        current.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            finish()
            line = line[2:].strip()
        if ":" not in line:
            raise ValueError(f"{name} is not a tuple list")
        key, value = line.split(":", 1)
        current[key.strip()] = value.strip()
    finish()
    if not found:
        raise ValueError(f"{name} is not a tuple list")
    return found


def load_users(path: Path | None = None) -> list[tuple[str, str]]:
    source = path or users_path()
    if not source.exists():
        raise FileNotFoundError(f"no users at {source}")
    found = _parse_records(source.read_text(), source.name, ("id", "group"))
    error = validate_users(found)
    if error:
        raise ValueError(error)
    return found


def save_users(users: list[tuple[str, str]], path: Path | None = None) -> None:
    target = path or users_path()
    lines = []
    for user_id, group in users:
        lines.append(f"- id: {user_id}")
        lines.append(f"  group: {group}")
    write_text(target, "\n".join(lines) + "\n")


def validate_users(users: list[tuple[str, str]]) -> str | None:
    if not users:
        return "a publish needs at least one user"
    seen: set[tuple[str, str]] = set()
    for user_id, group in users:
        if not NAME.match(user_id):
            return "a user id is a short lowercase name"
        if not NAME.match(group):
            return "a group is a short lowercase name"
        if (user_id, group) in seen:
            return f"duplicate user {user_id} in {group}"
        seen.add((user_id, group))
    return None


def users_from_tuples(tuples: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for user, relation, obj in tuples:
        if relation != "member" or not user.startswith("user:") or not obj.startswith("group:"):
            continue
        found.append((user.split(":", 1)[1], obj.split(":", 1)[1]))
    return found


def with_members(tuples: list[tuple[str, str, str]], users: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    members = [(f"user:{user_id}", "member", f"group:{group}") for user_id, group in users]
    rest = [item for item in tuples if item[1] != "member"]
    return members + rest


def _parse_records(text: str, name: str, keys: tuple[str, ...]) -> list[tuple[str, ...]]:
    found: list[tuple[str, ...]] = []
    current: dict[str, str] = {}

    def finish() -> None:
        if not current:
            return
        if set(current) != set(keys):
            raise ValueError(f"{name} has a row that is not a record")
        found.append(tuple(current[key] for key in keys))
        current.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            finish()
            line = line[2:].strip()
        if ":" not in line:
            raise ValueError(f"{name} is not a list")
        key, value = line.split(":", 1)
        current[key.strip()] = value.strip()
    finish()
    if not found:
        raise ValueError(f"{name} is not a list")
    return found


def validate_tuples(tuples: list[tuple[str, str, str]]) -> str | None:
    seen: set[tuple[str, str, str]] = set()
    for user, relation, obj in tuples:
        kind = RELATIONS.get(relation)
        if kind is None:
            return f"unknown relation {relation}"
        subject, target = kind
        if not user.startswith(subject + ":"):
            return f"{relation} starts with {subject}:"
        if not obj.startswith(target + ":"):
            return f"{relation} points at {target}:"
        if user.endswith(":") or obj.endswith(":"):
            return "a tuple is missing a name"
        if (user, relation, obj) in seen:
            return f"duplicate tuple {user} {relation} {obj}"
        seen.add((user, relation, obj))
    if not tuples:
        return "a publish needs at least one tuple"
    return None


def write_text(path: Path, text: str) -> None:
    missing: list[Path] = []
    current = path.parent
    while not current.exists():
        missing.append(current)
        current = current.parent
    owner = (current.stat().st_uid, current.stat().st_gid) if current.exists() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.chmod(path, 0o664)
    if not owner or owner[0] == 0:
        return
    try:
        for directory in missing:
            if directory.exists():
                os.chown(directory, *owner)
                os.chmod(directory, 0o775)
        os.chown(path, *owner)
    except OSError:
        pass
