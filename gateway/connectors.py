"""Ledger connectors loaded from CONNECTORS_DIR.

A rule names one of these. The SELECT is the file. A caller may add a filter
only on the identifying columns. The columns that decide payable stay out of
that filter. The caller cannot send SQL.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

ROW_LIMIT = 20
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_cache: dict[str, Connector] | None = None


class ConnectorError(Exception):
    """A connector file cannot be loaded."""


class PredicateError(Exception):
    """The filter names a column the query is not allowed to use."""


@dataclass(frozen=True)
class Identify:
    name: str
    type: str


@dataclass(frozen=True)
class Connector:
    name: str
    argument: str
    vault_role: str
    sql: str
    fields: tuple[str, ...]
    labels: dict[str, str]
    identify: tuple[Identify, ...]
    decide: tuple[str, ...]
    tables: str
    noun: str


def connectors_dir() -> Path:
    override = os.environ.get("CONNECTORS_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "connectors"


def all_connectors() -> dict[str, Connector]:
    global _cache
    if _cache is None:
        _cache = _load(connectors_dir())
    return _cache


def connector_for(name: str) -> Connector:
    found = all_connectors().get(str(name or ""))
    if found is None:
        raise ConnectorError(f"record {name!r} has no connector")
    return found


def id_query(connector: Connector) -> str:
    return f"{_wrapped(connector)}\nWHERE row.{connector.argument} = %s"


def compile_query(connector: Connector, where: object, key: int | None = None) -> tuple[str, list, str]:
    """Return the statement to run, its parameters, and the statement to store."""
    if where is None:
        where = []
    if not isinstance(where, list):
        raise PredicateError("where is a list of filters")
    if len(where) > 8:
        raise PredicateError("where has too many filters")
    pieces: list[tuple[str, list, str]] = []
    if key is not None:
        pieces.append((f"row.{connector.argument} = %s", [key], f"row.{connector.argument} = {int(key)}"))
    for item in where:
        pieces.append(_clause(connector, item))
    if not pieces:
        raise PredicateError("the question did not name a row")
    params: list = []
    shown: list[str] = []
    for sql, values, display in pieces:
        params.extend(values)
        shown.append(display)
    suffix = f"\nWHERE {' AND '.join(sql for sql, _values, _display in pieces)}\nORDER BY row.{connector.argument}\nLIMIT {ROW_LIMIT}"
    visible = f"\nWHERE {' AND '.join(shown)}\nORDER BY row.{connector.argument}\nLIMIT {ROW_LIMIT}"
    return _wrapped(connector) + suffix, params, _wrapped(connector) + visible


def _wrapped(connector: Connector) -> str:
    return f"SELECT * FROM (\n{connector.sql.strip()}\n) AS row"


def _clause(connector: Connector, item: object) -> tuple[str, list, str]:
    if not isinstance(item, dict):
        raise PredicateError("a filter is not a record")
    column = str(item.get("column") or "")
    op = str(item.get("op") or "")
    if not _NAME.match(column):
        raise PredicateError(f"{column} is not a column this query can name")
    if column in connector.decide:
        raise PredicateError(f"{column} decides the row. The query cannot filter on it")
    known = {col.name: col for col in connector.identify}
    if column not in known:
        raise PredicateError(f"{column} is not a column this query can name")
    kind = known[column].type
    if op == "eq" and kind == "number":
        number = _number(item.get("value"))
        return f"row.{column} = %s", [number], f"row.{column} = {_show_number(number)}"
    if op == "eq" and kind == "text":
        text = _phrase(item.get("value"))
        return f"lower(row.{column}) = lower(%s)", [text], f"lower(row.{column}) = lower('{_quote(text)}')"
    if op == "contains" and kind == "text":
        text = _phrase(item.get("value"))
        pattern = f"%{text.lower()}%"
        return f"lower(row.{column}) LIKE %s", [pattern], f"lower(row.{column}) LIKE '{_quote(pattern)}'"
    raise PredicateError(f"{column} does not take {op or 'that comparison'}")


def _number(value: object) -> Decimal:
    if isinstance(value, bool) or isinstance(value, str) and not value.strip():
        raise PredicateError("a number filter needs a number")
    try:
        number = Decimal(str(value))
    except Exception as exc:
        raise PredicateError("a number filter needs a number") from exc
    if not number.is_finite():
        raise PredicateError("a number filter needs a number")
    return number


def _show_number(number: Decimal) -> str:
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _phrase(value: object) -> str:
    if not isinstance(value, str):
        raise PredicateError("a text filter needs text")
    text = " ".join(value.replace("-", " ").split())
    if not text or len(text) > 80:
        raise PredicateError("a text filter needs a short phrase")
    return text


def _quote(value: str) -> str:
    return value.replace("'", "''")


def _load(root: Path) -> dict[str, Connector]:
    if not root.is_dir():
        raise ConnectorError(f"no connectors in {root}")
    yaml = _yaml()
    found: dict[str, Connector] = {}
    for path in sorted(root.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text())
        if not isinstance(raw, dict):
            raise ConnectorError(f"{path.name} is not a connector")
        connector = _connector(raw, path.name)
        if connector.name in found:
            raise ConnectorError(f"two connectors use {connector.name}")
        found[connector.name] = connector
    if not found:
        raise ConnectorError(f"no connectors in {root}")
    return found


def _connector(raw: dict, filename: str) -> Connector:
    name = str(raw.get("name") or "")
    argument = str(raw.get("argument") or "")
    role = str(raw.get("vault_role") or "")
    sql = str(raw.get("sql") or "").strip()
    if not _NAME.match(name) or not _NAME.match(argument) or not role or not sql:
        raise ConnectorError(f"{filename} needs a name, an argument, a Vault role, and a SELECT")
    if not sql.lower().startswith("select") or ";" in sql:
        raise ConnectorError(f"{filename} is one SELECT")
    fields, labels = _fields(raw.get("fields"), filename)
    if argument not in fields:
        raise ConnectorError(f"{filename} argument {argument} is not a selected column")
    identify = _identify(raw.get("identify"), fields, filename)
    decide = _decide(raw.get("decide"), fields, {col.name for col in identify}, filename)
    return Connector(
        name=name,
        argument=argument,
        vault_role=role,
        sql=sql,
        fields=fields,
        labels=labels,
        identify=identify,
        decide=decide,
        tables=str(raw.get("tables") or ""),
        noun=str(raw.get("noun") or name),
    )


def _fields(value: object, filename: str) -> tuple[tuple[str, ...], dict[str, str]]:
    if not isinstance(value, list) or not value:
        raise ConnectorError(f"{filename} needs selected columns")
    names: list[str] = []
    labels: dict[str, str] = {}
    for item in value:
        if isinstance(item, str):
            column, label = item, item
        elif isinstance(item, dict):
            column, label = str(item.get("name") or ""), str(item.get("label") or item.get("name") or "")
        else:
            raise ConnectorError(f"{filename} has a column that is not a name")
        if not _NAME.match(column):
            raise ConnectorError(f"{filename} column {column} is not a name")
        if column in labels:
            raise ConnectorError(f"{filename} repeats {column}")
        names.append(column)
        labels[column] = label or column
    return tuple(names), labels


def _identify(value: object, fields: tuple[str, ...], filename: str) -> tuple[Identify, ...]:
    if not isinstance(value, list) or not value:
        raise ConnectorError(f"{filename} needs identifying columns")
    found: list[Identify] = []
    seen: set[str] = set()
    allowed = set(fields)
    for item in value:
        if not isinstance(item, dict):
            raise ConnectorError(f"{filename} has an identifying column that is not a record")
        column = str(item.get("name") or "")
        kind = str(item.get("type") or "")
        if column not in allowed or column in seen or kind not in {"text", "number"}:
            raise ConnectorError(f"{filename} identifying column {column or '?'} is not a selected text or number column")
        seen.add(column)
        found.append(Identify(column, kind))
    return tuple(found)


def _decide(value: object, fields: tuple[str, ...], identify: set[str], filename: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ConnectorError(f"{filename} decide is a list of columns")
    found: list[str] = []
    allowed = set(fields)
    for item in value:
        column = str(item or "")
        if column not in allowed or column in identify or column in found:
            raise ConnectorError(f"{filename} decide column {column or '?'} is not a selected column outside the identifying list")
        found.append(column)
    return tuple(found)


def _yaml():
    import yaml
    return yaml
