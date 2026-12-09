"""Drafts, reviews, and the files a publish writes.

A rule publish reloads the running gateway only after the fixtures pass.
A tuple publish writes the current OpenFGA store after the assertions pass.
A model is stored on disk and is not sent to that store.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

import yaml

from gateway.authz_data import (
    EXPECT,
    load_tuples,
    policy_root,
    save_tuples,
    save_users,
    tuples_path,
    users_from_tuples,
    users_path,
    validate_tuples,
    validate_users,
    with_members,
    write_text,
)
from gateway.history import archive
from gateway.fga_admin import FgaError, live_store, model_document, read_model, read_tuples, sync_tuples, trial
from gateway.rules import HITS, RuleLoadError, dump_rule, read_rules, rules_dir

CANARY = "compensation figures"
RULE_ID = re.compile(r"^[a-z][a-z0-9._-]{0,63}$")
MEANING = (
    "tool", "record", "corpus", "question", "hit", "when_all", "table", "cite",
    "when_payable", "when_refused", "when_missing", "when_unnamed", "when_declined",
    "answer_when_query_has", "decline_when_query_has", "decline",
)


def rules_directory() -> Path:
    override = os.environ.get("RULES_DIR")
    if override:
        return Path(override)
    return rules_dir()


def payroll_path() -> Path:
    override = os.environ.get("PAYROLL_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "corpus" / "payroll" / "staff-pay.md"


def model_path() -> Path:
    override = os.environ.get("FGA_MODEL_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "model" / "authorization-model.json"


def proposed_model_path() -> Path:
    override = os.environ.get("PROPOSED_MODEL_PATH")
    if override:
        return Path(override)
    return model_path().parent / "proposed.json"


def draft_dir() -> Path:
    return policy_root() / "drafts"


def rule_draft_path(rule_id: str) -> Path:
    return draft_dir() / "rules" / f"{rule_id}.json"


def tuple_draft_path() -> Path:
    return draft_dir() / "tuples.json"


def user_draft_path() -> Path:
    return draft_dir() / "users.json"


def normalize_rule(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("the rule is not an object")
    rule_id = str(raw.get("id") or "").strip()
    if not RULE_ID.match(rule_id):
        raise ValueError("the rule id is a short lowercase name")
    try:
        version = int(raw.get("version"))
    except (TypeError, ValueError):
        raise ValueError("version is a whole number") from None
    if version < 1:
        raise ValueError("version starts at 1")
    fixtures = raw.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("a rule needs at least one fixture")
    hit = str(raw.get("hit") or "all").strip()
    if hit not in HITS:
        raise ValueError("the hit policy is all, first, unique, collect, or any")
    rule = {
        "id": rule_id,
        "tool": str(raw.get("tool") or "").strip(),
        "version": version,
        "record": str(raw.get("record") or "").strip(),
        "corpus": str(raw.get("corpus") or "").strip(),
        "question": str(raw.get("question") or "").strip(),
        "cite": str(raw.get("cite") or "").strip(),
        "when_payable": str(raw.get("when_payable") or "").strip(),
        "when_refused": str(raw.get("when_refused") or "").strip(),
        "when_missing": str(raw.get("when_missing") or "").strip(),
        "when_unnamed": str(raw.get("when_unnamed") or "").strip(),
        "when_declined": str(raw.get("when_declined") or "").strip(),
        "answer_when_query_has": _words(raw.get("answer_when_query_has")),
        "decline_when_query_has": _words(raw.get("decline_when_query_has")),
        "decline": str(raw.get("decline") or "").strip(),
        "asks": _lines(raw.get("asks")),
        "fixtures": [_fixture(item) for item in fixtures],
    }
    when_all = raw.get("when_all")
    table = raw.get("table")
    if hit == "all":
        if table not in (None, []):
            raise ValueError("hit all uses conditions, not a table")
        if not isinstance(when_all, list) or not when_all:
            raise ValueError("a rule needs at least one condition")
        rule["when_all"] = [_condition(item) for item in when_all]
    else:
        if when_all not in (None, []):
            raise ValueError("a decision table replaces the conditions")
        if not isinstance(table, list) or not table:
            raise ValueError("a decision table needs at least one row")
        rule["hit"] = hit
        rule["table"] = [_table_row(item) for item in table]
    if not rule["tool"]:
        raise ValueError("the rule needs a tool name")
    if not rule["cite"]:
        raise ValueError("the rule needs a clause")
    return rule


def version_error(candidate: dict, published: dict | None) -> str | None:
    if published is None:
        return None
    if _meaning(candidate) == _meaning(published):
        return None
    try:
        current = int(published.get("version"))
    except (TypeError, ValueError):
        current = 0
    if int(candidate["version"]) <= current:
        return f"version must be greater than {current} when the clause or the decision changes"
    return None


def check_rule(candidate: dict) -> str | None:
    published = load_published_rule(candidate["id"])
    problem = version_error(candidate, published)
    if problem:
        return problem
    directory = rules_directory()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        if directory.exists():
            for path in directory.glob("*.yaml"):
                if path.stem == candidate["id"]:
                    continue
                (root / path.name).write_text(path.read_text())
        (root / f"{candidate['id']}.yaml").write_text(dump_rule(candidate))
        try:
            read_rules(root)
        except RuleLoadError as exc:
            return str(exc)
    memo = payroll_path()
    if memo.exists():
        text = memo.read_text()
        if CANARY not in text:
            return "payroll canary missing"
        if CANARY in candidate["cite"] or CANARY in candidate["decline"]:
            return "a rule contains the payroll canary"
    return None


def load_published_rule(rule_id: str) -> dict | None:
    path = rules_directory() / f"{rule_id}.yaml"
    if not path.exists():
        return None
    loaded = yaml.safe_load(path.read_text())
    if not isinstance(loaded, dict):
        return None
    return loaded


def list_published_rules() -> list[dict]:
    directory = rules_directory()
    if not directory.exists():
        return []
    found = []
    for path in sorted(directory.glob("*.yaml")):
        loaded = yaml.safe_load(path.read_text())
        if isinstance(loaded, dict):
            found.append(loaded)
    return found


def list_rule_drafts() -> list[dict]:
    root = draft_dir() / "rules"
    if not root.exists():
        return []
    found = []
    for path in sorted(root.glob("*.json")):
        found.append(json.loads(path.read_text()))
    return found


def save_rule_draft(person: str, raw: dict, status: str) -> dict:
    rule = normalize_rule(raw)
    problem = check_rule(rule) if status == "pending_review" else _shape_error(rule)
    if problem:
        raise ValueError(problem)
    document = {"status": status, "author": person, "rule": rule}
    write_text(rule_draft_path(rule["id"]), json.dumps(document, indent=2) + "\n")
    return document


def rule_draft(rule_id: str) -> dict | None:
    path = rule_draft_path(rule_id)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def set_rule_status(rule_id: str, status: str) -> dict:
    document = rule_draft(rule_id)
    if document is None:
        raise ValueError("there is no draft of that rule")
    document["status"] = status
    write_text(rule_draft_path(rule_id), json.dumps(document, indent=2) + "\n")
    return document


def write_published_rule(rule: dict) -> tuple[Path, str | None]:
    path = rules_directory() / f"{rule['id']}.yaml"
    previous = path.read_text() if path.exists() else None
    write_text(path, dump_rule(rule))
    return path, previous


def restore_rule_file(path: Path, previous: str | None) -> None:
    if previous is None:
        if path.exists():
            path.unlink()
        return
    write_text(path, previous)


def clear_rule_draft(rule_id: str) -> None:
    path = rule_draft_path(rule_id)
    if path.exists():
        path.unlink()


def tuple_draft() -> dict | None:
    path = tuple_draft_path()
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save_tuple_draft(person: str, raw_tuples: list, status: str) -> dict:
    tuples = _tuple_list(raw_tuples)
    if status == "pending_review":
        problem = validate_tuples(tuples)
        if problem:
            raise ValueError(problem)
    document = {"status": status, "author": person, "tuples": [_tuple_dict(item) for item in tuples]}
    write_text(tuple_draft_path(), json.dumps(document, indent=2) + "\n")
    return document


def set_tuple_status(status: str) -> dict:
    document = tuple_draft()
    if document is None:
        raise ValueError("there is no tuple draft")
    document["status"] = status
    write_text(tuple_draft_path(), json.dumps(document, indent=2) + "\n")
    return document


def clear_tuple_draft() -> None:
    path = tuple_draft_path()
    if path.exists():
        path.unlink()


def draft_tuples(document: dict) -> list[tuple[str, str, str]]:
    return _tuple_list(document.get("tuples") or [])


def publish_tuples(tuples: list[tuple[str, str, str]]) -> str | None:
    problem = write_published_tuples(tuples)
    if problem:
        return problem
    clear_tuple_draft()
    return None


def write_published_tuples(tuples: list[tuple[str, str, str]]) -> str | None:
    problem = validate_tuples(tuples)
    if problem:
        return problem
    derived = users_from_tuples(tuples)
    problem = validate_users(derived)
    if problem:
        return problem
    try:
        store, model_id = live_store()
        model = read_model(store, model_id)
    except FgaError as exc:
        return str(exc)
    failures = trial(model, tuples, EXPECT)
    if failures:
        return "The assertions failed. The live store was not changed.\n" + "\n".join(failures)
    try:
        sync_tuples(store, model_id, tuples)
    except FgaError as exc:
        return str(exc)
    previous_tuples = tuples_path().read_text() if tuples_path().exists() else None
    previous_users = users_path().read_text() if users_path().exists() else None
    save_tuples(tuples)
    save_users(derived)
    archive("tuples", "tuples", previous_tuples, tuples_path().read_text(), ".yaml")
    archive("users", "users", previous_users, users_path().read_text(), ".yaml")
    return None


def user_draft() -> dict | None:
    path = user_draft_path()
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save_user_draft(person: str, raw_users: list, status: str) -> dict:
    users = _user_list(raw_users)
    if status == "pending_review":
        problem = validate_users(users)
        if problem:
            raise ValueError(problem)
    document = {"status": status, "author": person, "users": [{"id": user_id, "group": group} for user_id, group in users]}
    write_text(user_draft_path(), json.dumps(document, indent=2) + "\n")
    return document


def set_user_status(status: str) -> dict:
    document = user_draft()
    if document is None:
        raise ValueError("there is no user draft")
    document["status"] = status
    write_text(user_draft_path(), json.dumps(document, indent=2) + "\n")
    return document


def clear_user_draft() -> None:
    path = user_draft_path()
    if path.exists():
        path.unlink()


def draft_users(document: dict) -> list[tuple[str, str]]:
    return _user_list(document.get("users") or [])


def publish_user_directory(users: list[tuple[str, str]]) -> str | None:
    problem = validate_users(users)
    if problem:
        return problem
    try:
        current = load_tuples()
    except (FileNotFoundError, ValueError) as exc:
        return str(exc)
    problem = write_published_tuples(with_members(current, users))
    if problem:
        return problem
    clear_user_draft()
    return None


def _user_list(raw: list) -> list[tuple[str, str]]:
    if not isinstance(raw, list):
        raise ValueError("users are a list")
    found: list[tuple[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("a user is not a record")
        found.append((str(item.get("id") or "").strip(), str(item.get("group") or "").strip()))
    return found


def read_proposed_model() -> dict | None:
    path = proposed_model_path()
    if not path.exists():
        return None
    return json.loads(path.read_text())


def read_file_model() -> dict:
    return json.loads(model_path().read_text())


def save_proposed_model(raw: dict) -> dict:
    document = model_document(raw)
    write_text(proposed_model_path(), json.dumps(document, indent=2) + "\n")
    return document


def check_proposed_model() -> str | None:
    proposed = read_proposed_model()
    if proposed is None:
        return "Save the model first."
    try:
        tuples = load_tuples()
    except (FileNotFoundError, ValueError) as exc:
        return str(exc)
    failures = trial(proposed, tuples, EXPECT)
    if failures:
        return "The model failed the assertions. The running gateway was not changed.\n" + "\n".join(failures)
    return None


def stage_proposed_model() -> str | None:
    problem = check_proposed_model()
    if problem:
        return problem
    proposed = read_proposed_model()
    if proposed is None:
        return "Save the model first."
    text = json.dumps(proposed, indent=2) + "\n"
    previous = model_path().read_text() if model_path().exists() else None
    write_text(model_path(), text)
    archive("model", "authorization-model", previous, text, ".json")
    return None


def running_model() -> dict:
    try:
        store, model_id = live_store()
        return {"id": model_id, "document": read_model(store, model_id), "error": ""}
    except FgaError as exc:
        return {"id": os.environ.get("FGA_MODEL_ID", ""), "document": None, "error": str(exc)}


def live_tuple_drift() -> str:
    try:
        store, _model = live_store()
        live = set(read_tuples(store))
    except FgaError as exc:
        return str(exc)
    try:
        filed = set(load_tuples())
    except (FileNotFoundError, ValueError) as exc:
        return str(exc)
    if live == filed:
        return ""
    return "The OpenFGA store and policy/tuples.yaml differ. Publish again to make the file the store."


def _shape_error(rule: dict) -> str | None:
    """A draft can be saved before it passes fixtures. The shape still has to load."""
    try:
        normalize_rule(rule)
    except ValueError as exc:
        return str(exc)
    return None


def _meaning(rule: dict) -> dict:
    found = {}
    for key in MEANING:
        value = rule.get(key)
        if key in {"cite", "question", "decline"}:
            found[key] = str(value or "").strip()
        elif key in {"answer_when_query_has", "decline_when_query_has"}:
            found[key] = list(value or [])
        elif key in {"when_payable", "when_refused", "when_missing", "when_unnamed", "when_declined"}:
            found[key] = str(value or "").strip()
        else:
            found[key] = value
    return found


def _lines(value) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in value.splitlines() if part.strip()]
    if isinstance(value, list):
        return [str(part).strip() for part in value if str(part).strip()]
    return []


def _words(value) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, list):
        return [str(part).strip() for part in value if str(part).strip()]
    return []


def _condition(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("a condition is not an object")
    op = str(raw.get("op") or "").strip()
    if op == "expr":
        expr = str(raw.get("expr") or "").strip()
        if not expr:
            raise ValueError("an expression is empty")
        return {"op": "expr", "expr": expr, "reason": str(raw.get("reason") or "").strip()}
    condition = {
        "field": str(raw.get("field") or "").strip(),
        "op": op,
        "reason": str(raw.get("reason") or "").strip(),
    }
    other = str(raw.get("other") or "").strip()
    if other:
        condition["other"] = other
    elif op == "in":
        condition["value"] = _words(raw.get("value"))
    elif raw.get("value") not in (None, ""):
        condition["value"] = raw.get("value")
    return condition


def _table_row(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("a table row is not an object")
    when = raw.get("when")
    if isinstance(when, str):
        when = [when]
    if not isinstance(when, list) or not when:
        raise ValueError("a table row needs an expression")
    exprs = [str(item).strip() for item in when]
    if any(not item for item in exprs):
        raise ValueError("a table row has an empty expression")
    payable = bool(raw.get("payable"))
    reason = str(raw.get("reason") or "").strip()
    if not payable and not reason:
        raise ValueError("a row that is not payable needs a reason")
    return {"when": exprs, "payable": payable, "reason": reason}


def _fixture(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("a fixture is not an object")
    row = raw.get("row") if isinstance(raw.get("row"), dict) else {}
    cleaned = {}
    for key, value in row.items():
        if value is None or value == "":
            cleaned[str(key)] = None
        else:
            cleaned[str(key)] = value
    reasons = raw.get("reasons")
    if isinstance(reasons, str):
        reasons = [part.strip() for part in reasons.split(",") if part.strip()]
    return {
        "name": str(raw.get("name") or "").strip(),
        "payable": bool(raw.get("payable")),
        "reasons": [str(item) for item in (reasons or [])],
        "row": cleaned,
    }


def _tuple_list(raw) -> list[tuple[str, str, str]]:
    if not isinstance(raw, list):
        raise ValueError("tuples are a list")
    found = []
    for item in raw:
        if isinstance(item, dict):
            found.append((str(item.get("user") or "").strip(), str(item.get("relation") or "").strip(), str(item.get("object") or "").strip()))
        elif isinstance(item, (list, tuple)) and len(item) == 3:
            found.append((str(item[0]).strip(), str(item[1]).strip(), str(item[2]).strip()))
        else:
            raise ValueError("a tuple needs a subject, a relation, and an object")
    problem = validate_tuples(found)
    if problem:
        raise ValueError(problem)
    return found


def _tuple_dict(item: tuple[str, str, str]) -> dict:
    user, relation, obj = item
    return {"user": user, "relation": relation, "object": obj}
