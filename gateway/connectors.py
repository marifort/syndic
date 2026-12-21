"""Ledger connectors loaded from CONNECTORS_DIR.

A rule names one of these. The SELECT is the file. A caller may add a filter
only on the identifying columns. The columns that decide payable stay out of
that filter. A connector that records a row also carries the columns, the
checks, and the INSERT. The caller cannot send SQL.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

ROW_LIMIT = 20
MAX_FILTERS = 8
# The comparisons a filter may use, by the type of the identifying column.
# _clause refuses anything else, and where_schema publishes the same list.
OPS = {"number": ("eq",), "text": ("eq", "contains")}
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_ROLE = re.compile(r"^[A-Za-z0-9_-]+$")
_PLACEHOLDER = re.compile(r"(?<!%)%s")
_BAD_PLACEHOLDER = re.compile(r"%(?!s|%)")
_RESERVED_TOOLS = {"console", "search_policy", "list_decisions"}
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
class WriteColumn:
    name: str
    label: str
    type: str
    required: bool
    assign: bool
    hint: str


@dataclass(frozen=True)
class WriteCheck:
    when: str
    sql: str
    bind: tuple[str, ...]
    into: tuple[tuple[str, str], ...]
    missing: str
    same: tuple[str, str, str] | None


@dataclass(frozen=True)
class WriteInsert:
    sql: str
    bind: tuple[str, ...]
    duplicate: str


@dataclass(frozen=True)
class WriteAssign:
    column: str
    lock: int
    sql: str


@dataclass(frozen=True)
class Write:
    tool: str
    vault_role: str
    table: str
    description: str
    intro: str
    headline: str
    probe: str
    examples: tuple[str, ...]
    columns: tuple[WriteColumn, ...]
    checks: tuple[WriteCheck, ...]
    insert: WriteInsert
    assign: WriteAssign | None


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
    write: Write | None = None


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


def reload_connectors() -> str | None:
    """Read the connector directory again. A bad file leaves the previous set in place."""
    global _cache
    try:
        fresh = _load(connectors_dir())
    except ConnectorError as exc:
        return str(exc)
    _cache = fresh
    return None


def parse_connector(raw: dict, filename: str = "connector.yaml") -> Connector:
    """Raise ConnectorError when a form's document is not a connector."""
    if not isinstance(raw, dict):
        raise ConnectorError(f"{filename} is not a connector")
    return _connector(raw, filename)


def connector_for(name: str) -> Connector:
    found = all_connectors().get(str(name or ""))
    if found is None:
        raise ConnectorError(f"record {name!r} has no connector")
    return found


def connector_to_record(name: str = "") -> Connector:
    """The connector a record sentence writes. One write can be unnamed."""
    if name:
        found = connector_for(name)
        if found.write is None:
            raise ConnectorError(f"{found.name} does not record a row")
        return found
    writable = [item for item in all_connectors().values() if item.write is not None]
    if len(writable) == 1:
        return writable[0]
    if not writable:
        raise ConnectorError("no connector records a row")
    raise ConnectorError("name the connector to record")


def connector_for_tool(name: str) -> Connector | None:
    for connector in all_connectors().values():
        if connector.write is not None and connector.write.tool == name:
            return connector
    return None


def id_query(connector: Connector) -> str:
    return f"{_wrapped(connector)}\nWHERE row.{connector.argument} = %s"


def compile_query(connector: Connector, where: object, key: int | None = None) -> tuple[str, list, str]:
    """Return the statement to run, its parameters, and the statement to store."""
    if where is None:
        where = []
    if not isinstance(where, list):
        raise PredicateError("where is a list of filters")
    if len(where) > MAX_FILTERS:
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


def where_schema(connector: Connector) -> dict:
    """The JSON Schema of the `where` argument, drawn from the connector.

    One entry per identifying column, so a caller can build a filter from
    tools/list alone: the column name, the comparisons that column takes, and
    the type of the value. A column that decides the answer is not listed.
    The gateway still checks every filter in compile_query. This only says
    what that check will accept.
    """
    options = []
    for column in connector.identify:
        options.append({
            "type": "object",
            "properties": {
                "column": {"const": column.name},
                "op": {"enum": list(OPS.get(column.type, ()))},
                "value": {"type": "number" if column.type == "number" else "string"},
            },
            "required": ["column", "op", "value"],
            "additionalProperties": False,
        })
    return {"type": "array", "maxItems": MAX_FILTERS, "items": {"oneOf": options}}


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
    if op not in OPS.get(kind, ()):
        raise PredicateError(f"{column} does not take {op or 'that comparison'}")
    if op == "eq" and kind == "number":
        number = _number(item.get("value"))
        return f"row.{column} = %s", [number], f"row.{column} = {_show_number(number)}"
    if op == "eq" and kind == "text":
        text = _phrase(item.get("value"))
        return f"lower(row.{column}) = lower(%s)", [text], f"lower(row.{column}) = lower('{_quote(text)}')"
    if op == "contains" and kind == "text":
        text = _phrase(item.get("value"))
        pattern = f"%{_escape_like(text.lower())}%"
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


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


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
        if connector.write is not None:
            for other in found.values():
                if other.write is not None and other.write.tool == connector.write.tool:
                    raise ConnectorError(f"two connectors record with {connector.write.tool}")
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
        write=_write(raw.get("write"), filename) if raw.get("write") is not None else None,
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


def _write(value: object, filename: str) -> Write:
    if not isinstance(value, dict):
        raise ConnectorError(f"{filename} write is a record")
    tool = str(value.get("tool") or "")
    role = str(value.get("vault_role") or "")
    table = str(value.get("table") or "")
    if not _NAME.match(tool) or tool in _RESERVED_TOOLS:
        raise ConnectorError(f"{filename} write needs a tool name")
    if not _ROLE.match(role):
        raise ConnectorError(f"{filename} write needs a Vault role")
    if not _NAME.match(table):
        raise ConnectorError(f"{filename} write needs a table name")
    description = _sentence(value.get("description"), filename, "description")
    intro = _sentence(value.get("intro"), filename, "intro")
    headline = _sentence(value.get("headline"), filename, "headline")
    probe = _statement(value.get("probe"), "select", filename, "probe")
    if _placeholders(probe):
        raise ConnectorError(f"{filename} probe takes no values")
    examples = _examples(value.get("examples"), filename)
    columns = _write_columns(value.get("columns"), filename)
    known = {column.name for column in columns}
    checks = tuple(_check(item, known, filename) for item in _record_list(value.get("checks"), filename, "checks"))
    assign = _assign(value.get("assign"), columns, filename)
    insert = _insert(value.get("insert"), known, filename)
    return Write(
        tool=tool,
        vault_role=role,
        table=table,
        description=description,
        intro=intro,
        headline=headline,
        probe=probe,
        examples=examples,
        columns=columns,
        checks=checks,
        insert=insert,
        assign=assign,
    )


def _sentence(value: object, filename: str, label: str) -> str:
    text = str(value or "").strip()
    if not text or len(text) > 600:
        raise ConnectorError(f"{filename} write needs a {label}")
    return text


def _examples(value: object, filename: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise ConnectorError(f"{filename} write needs examples")
    found: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if not text or len(text) > 500:
            raise ConnectorError(f"{filename} has an example that is not a sentence")
        found.append(text)
    return tuple(found)


def _write_columns(value: object, filename: str) -> tuple[WriteColumn, ...]:
    if not isinstance(value, list) or not value:
        raise ConnectorError(f"{filename} write needs columns")
    found: list[WriteColumn] = []
    seen: set[str] = set()
    assigned = False
    for item in value:
        if not isinstance(item, dict):
            raise ConnectorError(f"{filename} has a write column that is not a record")
        column = str(item.get("name") or "")
        label = str(item.get("label") or column)
        kind = str(item.get("type") or "")
        if kind == "number" and item.get("integer") is True:
            kind = "integer"
        required = item.get("required") is True
        assign = item.get("assign") is True
        hint = str(item.get("hint") or "").strip()
        if len(hint) > 200:
            raise ConnectorError(f"{filename} write column {column or '?'} hint is too long")
        if not _NAME.match(column) or column in seen or kind not in {"text", "number", "integer"} or not label:
            raise ConnectorError(f"{filename} write column {column or '?'} needs a name, a label, and a type")
        if assign and (kind != "integer" or required or assigned):
            raise ConnectorError(f"{filename} assigns one optional whole-number column")
        seen.add(column)
        assigned = assigned or assign
        found.append(WriteColumn(column, label, kind, required, assign, hint))
    return tuple(found)


def _record_list(value: object, filename: str, label: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ConnectorError(f"{filename} write {label} is a list")
    return value


def _check(value: object, known: set[str], filename: str) -> WriteCheck:
    if not isinstance(value, dict):
        raise ConnectorError(f"{filename} has a check that is not a record")
    when = str(value.get("when") or "")
    if when and (when not in known or not _NAME.match(when)):
        raise ConnectorError(f"{filename} check runs when {when or '?'} is present, and that is not a write column")
    sql = _statement(value.get("sql"), "select", filename, "check")
    bind = _bind(value.get("bind"), known, sql, filename, "check")
    into = _into(value.get("into"), known, filename)
    missing = _sentence(value.get("missing"), filename, "check message")
    same = _same(value.get("same"), known, filename)
    return WriteCheck(when, sql, bind, into, missing, same)


def _into(value: object, known: set[str], filename: str) -> tuple[tuple[str, str], ...]:
    if value is None:
        return ()
    if not isinstance(value, dict) or not value:
        raise ConnectorError(f"{filename} check into is a map of names")
    found: list[tuple[str, str]] = []
    for dest, source in value.items():
        target = str(dest or "")
        origin = str(source or "")
        if not _NAME.match(target) or not _NAME.match(origin):
            raise ConnectorError(f"{filename} check into {target or '?'} is not a name")
        known.add(target)
        found.append((target, origin))
    return tuple(found)


def _same(value: object, known: set[str], filename: str) -> tuple[str, str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ConnectorError(f"{filename} check same is a record")
    left = str(value.get("left") or "")
    right = str(value.get("right") or "")
    reason = _sentence(value.get("reason"), filename, "check message")
    if left not in known or right not in known:
        raise ConnectorError(f"{filename} check compares {left or '?'} with {right or '?'}")
    return left, right, reason


def _assign(value: object, columns: tuple[WriteColumn, ...], filename: str) -> WriteAssign | None:
    named = [column for column in columns if column.assign]
    if value is None:
        if named:
            raise ConnectorError(f"{filename} {named[0].name} needs an assign statement")
        return None
    if not isinstance(value, dict) or len(named) != 1:
        raise ConnectorError(f"{filename} assign fills the optional whole-number column")
    column = str(value.get("column") or "")
    if column != named[0].name:
        raise ConnectorError(f"{filename} assign fills {named[0].name}")
    lock = value.get("lock")
    if isinstance(lock, bool) or not isinstance(lock, int) or lock < 0:
        raise ConnectorError(f"{filename} assign lock is a whole number")
    sql = _statement(value.get("sql"), "select", filename, "assign")
    if _placeholders(sql):
        raise ConnectorError(f"{filename} assign takes no values")
    return WriteAssign(column, lock, sql)


def _insert(value: object, known: set[str], filename: str) -> WriteInsert:
    if not isinstance(value, dict):
        raise ConnectorError(f"{filename} write needs an insert")
    sql = _statement(value.get("sql"), "insert", filename, "insert")
    bind = _bind(value.get("bind"), known, sql, filename, "insert")
    duplicate = _sentence(value.get("duplicate"), filename, "duplicate message")
    return WriteInsert(sql, bind, duplicate)


def _bind(value: object, known: set[str], sql: str, filename: str, label: str) -> tuple[str, ...]:
    if value is None:
        value = []
    if not isinstance(value, list) or any(not isinstance(item, str) or item not in known for item in value):
        raise ConnectorError(f"{filename} {label} binds write columns")
    if len(value) != _placeholders(sql):
        raise ConnectorError(f"{filename} {label} has a value for each placeholder")
    return tuple(str(item) for item in value)


def _statement(value: object, kind: str, filename: str, label: str) -> str:
    text = str(value or "").strip()
    if not text.lower().startswith(kind) or ";" in text or _BAD_PLACEHOLDER.search(text):
        raise ConnectorError(f"{filename} {label} is one {kind.upper()}")
    return text


def _placeholders(sql: str) -> int:
    return len(_PLACEHOLDER.findall(sql))


class _Literal(str):
    """A string PyYAML writes as a block scalar."""


def dump_connector(raw: dict) -> str:
    yaml = _yaml()
    text = yaml.safe_dump(_marked(raw), sort_keys=False, allow_unicode=True, width=88)
    return text if text.endswith("\n") else text + "\n"


def connector_documents() -> list[dict]:
    yaml = _yaml()
    found: list[dict] = []
    for path in sorted(connectors_dir().glob("*.yaml")):
        raw = yaml.safe_load(path.read_text())
        if isinstance(raw, dict):
            found.append(raw)
    return found


def _marked(value: object) -> object:
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if item is False or item is None:
                continue
            if key in {"sql", "probe"} and isinstance(item, str):
                block = item if item.endswith("\n") else item + "\n"
                out[key] = _Literal(block)
            else:
                out[key] = _marked(item)
        return out
    if isinstance(value, list):
        return [_marked(item) for item in value]
    return value


def _yaml():
    import yaml

    if not getattr(yaml, "_syndic_literal", False):
        def represent(dumper, data):
            return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")

        yaml.add_representer(_Literal, represent, Dumper=yaml.SafeDumper)
        yaml._syndic_literal = True
    return yaml
