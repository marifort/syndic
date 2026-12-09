"""Evaluate a published rule file. A passage cannot set payable."""
from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

from gateway.connectors import ConnectorError, connector_for
from gateway.expr import ExprError, holds, is_bool, names, parse

OPS = ("eq", "present", "lte", "gte", "in", "expr")
HITS = ("all", "first", "unique", "collect", "any")
RULE_KEYS = (
    "id", "tool", "version", "record", "corpus", "question", "hit", "when_all", "table", "cite",
    "when_payable", "when_refused", "when_missing", "when_unnamed", "when_declined",
    "answer_when_query_has", "decline_when_query_has", "decline", "asks", "fixtures",
)
HEADLINES = ("when_payable", "when_refused", "when_missing", "when_unnamed", "when_declined")


class RuleLoadError(Exception):
    """A rule file cannot be published. The running rules stay as they are."""


def rules_dir() -> Path:
    override = os.environ.get("RULES_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "rules"


def load_rules(directory: Path | None = None) -> dict[str, dict]:
    try:
        return read_rules(directory)
    except RuleLoadError as exc:
        raise SystemExit(str(exc)) from exc


def read_rules(directory: Path | None = None) -> dict[str, dict]:
    try:
        return _read_rules(directory or rules_dir())
    except (SystemExit, ConnectorError) as exc:
        raise RuleLoadError(str(exc)) from exc


def swap_rules(current: dict[str, dict], directory: Path | None = None) -> str | None:
    """Replace the running rules only when every file still passes its fixtures."""
    try:
        fresh = read_rules(directory)
    except RuleLoadError as exc:
        return str(exc)
    current.clear()
    current.update(fresh)
    return None


def _yaml():
    try:
        import yaml
    except ModuleNotFoundError as exc:
        raise RuleLoadError("the rule files are read in the gateway image") from exc
    return yaml


def dump_rule(rule: dict) -> str:
    ordered = {key: rule[key] for key in RULE_KEYS if key in rule}
    for key, value in rule.items():
        if key not in ordered:
            ordered[key] = value
    text = _yaml().safe_dump(ordered, sort_keys=False, allow_unicode=True, width=88)
    return text if text.endswith("\n") else text + "\n"


def _read_rules(root: Path) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for path in sorted(root.glob("*.yaml")):
        rule = _yaml().safe_load(path.read_text())
        if not isinstance(rule, dict):
            raise RuleLoadError(f"{path.name} is not a rule")
        tool = str(rule.get("tool") or "")
        if not tool:
            raise RuleLoadError(f"{path.name} has no tool name")
        if tool in found:
            raise RuleLoadError(f"two rules use tool {tool}")
        _validate(rule, path.name)
        if any(item.get("id") == rule.get("id") for item in found.values()):
            raise RuleLoadError(f"two rules use id {rule.get('id')}")
        for fixture in rule.get("fixtures") or []:
            result = evaluate(rule, fixture["row"])
            if result["payable"] is not fixture["payable"] or result["reasons"] != fixture["reasons"]:
                raise RuleLoadError(f"{path.name} fixture {fixture.get('name')} failed: {result}")
        found[tool] = rule
    if not found:
        raise RuleLoadError(f"no rules in {root}")
    return found


def evaluate(rule: dict, row: dict) -> dict:
    hit = str(rule.get("hit") or "all")
    if hit == "all":
        reasons = [str(condition["reason"]) for condition in rule["when_all"] if not _holds(condition, row)]
        payable = not reasons
    else:
        payable, reasons = _hit(hit, rule.get("table") or [], row)
    connector = connector_for(str(rule["record"]))
    result = {
        "rule_id": rule["id"],
        "rule_version": rule["version"],
        "cite": str(rule["cite"]).strip(),
        "payable": payable,
        "reasons": reasons,
    }
    for field in connector.fields:
        value = row.get(field)
        result[field] = str(value) if isinstance(value, Decimal) else value
    return result


def fill_template(template: str, row: dict | None = None) -> str:
    values = {str(key): "" if value is None else value for key, value in (row or {}).items()}

    class Blank(dict):
        def __missing__(self, key: str) -> str:
            return ""

    try:
        return str(template or "").format_map(Blank(values)).strip()
    except (ValueError, IndexError):
        return str(template or "").strip()


def passage_for(rule: dict, query: str) -> tuple[list[dict], str]:
    kind = _query_kind(rule, query)
    if kind == "answer":
        return [_passage(rule)], ""
    return [], str(rule.get("decline") or "No passage matches this question.")


def passages_for(rules: list[dict], query: str) -> tuple[list[dict], str]:
    """A decline word on any consulted rule suppresses every clause.

    Otherwise each rule whose answer words hit contributes its clause.
    """
    if not rules:
        return [], "No passage matches this question."
    kinds = [(rule, _query_kind(rule, query)) for rule in rules]
    declined = [rule for rule, kind in kinds if kind == "decline"]
    if declined:
        return [], str(declined[0].get("decline") or "No passage matches this question.")
    passages = [_passage(rule) for rule, kind in kinds if kind == "answer"]
    if passages:
        return passages, ""
    return [], str(rules[0].get("decline") or "No passage matches this question.")


def _passage(rule: dict) -> dict:
    connector = connector_for(str(rule["record"]))
    return {
        "source": rule["id"],
        "version": rule["version"],
        "tool": rule["tool"],
        "record": connector.name,
        "argument": connector.argument,
        "text": str(rule["cite"]).strip(),
    }


def _query_kind(rule: dict, query: str) -> str:
    lowered = query.lower()
    if any(term in lowered for term in rule.get("decline_when_query_has") or []):
        return "decline"
    if any(term in lowered for term in rule.get("answer_when_query_has") or []):
        return "answer"
    return "none"


def _holds(condition: dict, row: dict) -> bool:
    op = condition["op"]
    if op == "expr":
        try:
            tree = parse(str(condition.get("expr") or ""))
        except ExprError:
            return False
        return holds(tree, row)
    left = row.get(condition.get("field"))
    if op == "present":
        return left is not None and str(left) != ""
    if op == "eq":
        return str(left) == str(condition.get("value"))
    if op == "in":
        return str(left) in [str(item) for item in condition.get("value") or []]
    if op in {"lte", "gte"}:
        other = row.get(condition["other"]) if condition.get("other") else condition.get("value")
        if left is None or other is None:
            return False
        try:
            amount = Decimal(str(left))
            limit = Decimal(str(other))
        except Exception:
            return False
        return amount <= limit if op == "lte" else amount >= limit
    return False


def _hit(policy: str, table: list, row: dict) -> tuple[bool, list[str]]:
    matched = [(index, item) for index, item in enumerate(table, start=1) if _row_holds(item, row)]
    if policy == "first":
        if not matched:
            return False, ["no row matched"]
        index, item = matched[0]
        return (True, []) if item.get("payable") else (False, [_row_reason(item, index)])
    if policy == "unique":
        if len(matched) != 1:
            return False, ["no row matched" if not matched else "more than one row matched"]
        index, item = matched[0]
        return (True, []) if item.get("payable") else (False, [_row_reason(item, index)])
    if policy == "collect":
        if not matched:
            return False, ["no row matched"]
        reasons = [_row_reason(item, index) for index, item in matched if not item.get("payable")]
        return not reasons, reasons
    if policy == "any":
        if not matched:
            return False, ["no row matched"]
        flags = {bool(item.get("payable")) for _, item in matched}
        if len(flags) > 1:
            return False, ["rows disagree"]
        if True in flags:
            return True, []
        return False, [_row_reason(item, index) for index, item in matched]
    return False, ["no row matched"]


def _row_holds(item: dict, row: dict) -> bool:
    exprs = _row_exprs(item)
    if not exprs:
        return False
    for source in exprs:
        try:
            tree = parse(source)
        except ExprError:
            return False
        if not holds(tree, row):
            return False
    return True


def _row_exprs(item: dict) -> list[str]:
    when = item.get("when")
    if isinstance(when, str):
        return [when]
    if isinstance(when, list):
        return [str(part) for part in when]
    return []


def _row_reason(item: dict, index: int) -> str:
    text = str(item.get("reason") or "").strip()
    return text or f"row {index}"


def _validate(rule: dict, name: str) -> None:
    for key in ("id", "tool", "version", "cite", "fixtures", *HEADLINES):
        if not str(rule.get(key) or "").strip():
            raise RuleLoadError(f"{name} is missing {key}")
    corpus = str(rule.get("corpus") or "")
    if not corpus:
        raise RuleLoadError(f"{name} has no corpus")
    hit = str(rule.get("hit") or "all")
    if hit not in HITS:
        raise RuleLoadError(f"{name} hit policy {hit!r} is not one of {', '.join(HITS)}")
    connector = connector_for(str(rule.get("record") or ""))
    fields = set(connector.fields)
    when_all = rule.get("when_all")
    table = rule.get("table")
    has_when = isinstance(when_all, list) and len(when_all) > 0
    if hit == "all":
        if table not in (None, []):
            raise RuleLoadError(f"{name} uses conditions, so it cannot also have a table")
        if not has_when:
            raise RuleLoadError(f"{name} is missing when_all")
        for condition in when_all:
            _validate_condition(condition, fields, name, connector.name)
        return
    if when_all not in (None, []):
        raise RuleLoadError(f"{name} uses a decision table, so it cannot also have when_all")
    if not isinstance(table, list) or not table:
        raise RuleLoadError(f"{name} decision table is empty")
    for index, item in enumerate(table, start=1):
        _validate_row(item, index, fields, name)


def _validate_condition(condition: dict, fields: set[str], name: str, connector: str) -> None:
    op = condition.get("op")
    if op not in OPS or not condition.get("reason"):
        raise RuleLoadError(f"{name} has a condition the evaluator does not know")
    if op == "expr":
        _check_expr(str(condition.get("expr") or ""), fields, name)
        return
    if not condition.get("field"):
        raise RuleLoadError(f"{name} has a condition the evaluator does not know")
    if str(condition["field"]) not in fields:
        raise RuleLoadError(f"{name} field {condition['field']!r} is not on the {connector} connector")
    other = condition.get("other")
    if other is not None and str(other) not in fields:
        raise RuleLoadError(f"{name} field {other!r} is not on the {connector} connector")


def _validate_row(item: dict, index: int, fields: set[str], name: str) -> None:
    if not isinstance(item, dict):
        raise RuleLoadError(f"{name} row {index} is not an object")
    exprs = _row_exprs(item)
    if not exprs or any(not part.strip() for part in exprs):
        raise RuleLoadError(f"{name} row {index} needs an expression")
    for source in exprs:
        _check_expr(source, fields, f"{name} row {index}")
    if not item.get("payable") and not str(item.get("reason") or "").strip():
        raise RuleLoadError(f"{name} row {index} needs a reason")


def _check_expr(source: str, fields: set[str], name: str) -> None:
    try:
        tree = parse(source)
    except ExprError as exc:
        raise RuleLoadError(f"{name} expression: {exc}") from exc
    if not is_bool(tree):
        raise RuleLoadError(f"{name} expression needs a comparison")
    unknown = sorted(names(tree) - fields)
    if unknown:
        raise RuleLoadError(f"{name} field {unknown[0]!r} is not on the connector")


if __name__ == "__main__":
    rules = load_rules()
    print(f"rules ok: {', '.join(sorted(rules))}")
