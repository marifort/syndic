"""Record one row from a connector write.

The columns, the checks, and the INSERT are the connector file. The caller
sends values for those columns. This module binds them. It does not take SQL
from the caller. VAULT_RECORD_ROLE, when set, replaces the Vault role of the
tool record_invoice.
"""
from __future__ import annotations

import os
from decimal import Decimal

import psycopg

from gateway.connectors import Write
from gateway.rules import fill_template

PGHOST = os.environ.get("PGHOST", "postgres")
PGPORT = int(os.environ.get("PGPORT", "5432"))
PGDATABASE = os.environ.get("PGDATABASE", "payables")
_AMOUNT_LIMIT = Decimal("1000000000000")


class WriteRefusal(Exception):
    """The ledger refused the row. The credential is still revoked."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def role_for(write: Write) -> str:
    override = os.environ.get("VAULT_RECORD_ROLE", "")
    if override and write.tool == "record_invoice":
        return override
    return write.vault_role


def field_schema(write: Write) -> dict:
    """JSON schema for the model's field object. Every column is present. A missing value is null."""
    properties: dict[str, dict] = {}
    for column in write.columns:
        if column.type == "text":
            kind = "string"
        elif column.type == "integer":
            kind = "integer"
        else:
            kind = "number"
        properties[column.name] = {"type": [kind, "null"]}
    return {"type": "object", "properties": properties, "required": list(properties)}


def json_prompt(noun: str, write: Write) -> str:
    lines = [
        f"Fill the fields of one {noun} from the clerk's sentence.",
        "Reply with the JSON object only.",
    ]
    for column in write.columns:
        if column.type == "text":
            kind = "text"
        elif column.type == "integer":
            kind = "a whole number"
        else:
            kind = "a number"
        label = column.hint or column.label
        lines.append(f"{column.name} is {label}. It is {kind}. Use null when the sentence does not give it.")
    lines.append("Do not invent a value.")
    return " ".join(lines)


def tool_schema(write: Write) -> dict:
    properties: dict[str, dict] = {}
    required: list[str] = []
    for column in write.columns:
        if column.type == "text":
            kind = "string"
        elif column.type == "integer":
            kind = "integer"
        else:
            kind = "number"
        spec = {"type": kind}
        # An omitted id is null. Ollama drops the whole call when null is sent
        # for a plain integer, and the ledger is never opened.
        if not column.required:
            spec["nullable"] = True
        properties[column.name] = spec
        if column.required:
            required.append(column.name)
    return {"type": "object", "properties": properties, "required": required}


def prompt_for(noun: str, write: Write) -> str:
    lines = [
        f"You record one {noun} by calling the tool {write.tool} exactly once.",
        "Use only facts written in the clerk's sentence.",
    ]
    for column in write.columns:
        if column.type == "text":
            kind = "text"
        elif column.type == "integer":
            kind = "a whole number"
        else:
            kind = "a number"
        label = column.hint or column.label
        if column.assign or not column.required:
            lines.append(
                f"{column.name} is {label}. It is {kind}. "
                "When the sentence gives this value, include it. When it does not, omit the field. Do not send null."
            )
            continue
        lines.append(f"{column.name} is {label}. It is {kind}. Required.")
    lines.append("Do not invent a value.")
    required = [column.name for column in write.columns if column.required]
    if required:
        lines.append(
            f"Call the tool when {' and '.join(required)} is present. "
            f"If {' or '.join(required)} is missing, do not call the tool, and reply with one sentence that says what is missing."
        )
    return " ".join(lines)


def coerce(write: Write, raw: dict) -> tuple[dict | None, str | None]:
    """Turn a model or caller object into column values. Nothing is written here."""
    if not isinstance(raw, dict):
        return None, "The model did not return fields. Nothing was written."
    values: dict = {}
    missing: list[str] = []
    for column in write.columns:
        present = column.name in raw and raw.get(column.name) not in {None, ""}
        if not present:
            if column.required:
                missing.append(column.label.lower())
            else:
                values[column.name] = None
            continue
        if column.type == "text":
            text = " ".join(str(raw.get(column.name) or "").split())
            if not text or len(text) > 80:
                return None, f"The {column.label.lower()} was not usable. Nothing was written."
            values[column.name] = text
            continue
        if column.type == "integer":
            number = _integer(raw.get(column.name))
            if number is None:
                return None, f"The {column.label.lower()} was not a number. Nothing was written."
            values[column.name] = number
            continue
        amount = _amount(raw.get(column.name))
        if amount is None:
            return None, f"The {column.label.lower()} was not a number. Nothing was written."
        values[column.name] = amount
    if missing:
        return None, f"The model did not give {_and(missing)}. Nothing was written."
    return values, None


def json_values(values: dict) -> dict:
    """Column values the model call and the screen can encode."""
    plain: dict = {}
    for key, value in values.items():
        if isinstance(value, Decimal):
            plain[key] = int(value) if value == value.to_integral_value() else float(value)
        else:
            plain[key] = value
    return plain


def column_values(write: Write, stored: dict) -> dict:
    shown: dict = {}
    for column in write.columns:
        value = stored.get(column.name)
        if column.type == "number" and isinstance(value, Decimal):
            shown[column.name] = str(value)
        else:
            shown[column.name] = value
    return shown


def write_row(write: Write, username: str, password: str, person: str, values: dict) -> dict:
    stored = dict(values)
    with psycopg.connect(
        host=PGHOST, port=PGPORT, dbname=PGDATABASE, user=username, password=password,
        connect_timeout=5, options="-c statement_timeout=3000",
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('application_name', %s, false)", (person,))
            seen = cur.fetchone()
            application_name = "" if seen is None else str(seen[0])
            if application_name != person:
                raise RuntimeError("database session was not stamped with the person")
            try:
                _execute(cur, write, stored)
            except WriteRefusal as exc:
                return {
                    "recorded": False,
                    "reason": exc.reason,
                    "values": column_values(write, stored),
                    "application_name": application_name,
                }
            except psycopg.errors.UniqueViolation:
                conn.rollback()
                return {
                    "recorded": False,
                    "reason": _message(write.insert.duplicate, stored),
                    "values": column_values(write, stored),
                    "application_name": application_name,
                }
            return {
                "recorded": True,
                "reason": "",
                "values": column_values(write, stored),
                "application_name": application_name,
            }


def _execute(cur, write: Write, stored: dict) -> None:
    for check in write.checks:
        if check.when and stored.get(check.when) is None:
            continue
        cur.execute(check.sql, [stored[name] for name in check.bind])
        row = cur.fetchone()
        if row is None:
            raise WriteRefusal(_message(check.missing, stored))
        returned = {desc.name: value for desc, value in zip(cur.description, row)}
        for dest, source in check.into:
            if source not in returned:
                raise RuntimeError(f"the check did not return {source}")
            stored[dest] = returned[source]
        if check.same is not None:
            left, right, reason = check.same
            if not _equal(stored.get(left), stored.get(right)):
                raise WriteRefusal(_message(reason, stored))
    assign = write.assign
    if assign is not None and stored.get(assign.column) is None:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (assign.lock,))
        cur.execute(assign.sql)
        found = cur.fetchone()
        if found is None or found[0] is None:
            raise RuntimeError(f"{assign.column} was not assigned")
        stored[assign.column] = int(found[0])
    cur.execute(write.insert.sql, [stored[name] for name in write.insert.bind])


def _message(template: str, stored: dict) -> str:
    shown = {}
    for key, value in stored.items():
        if isinstance(value, Decimal):
            shown[key] = str(value)
        else:
            shown[key] = value
    return fill_template(template, shown)


def _equal(left: object, right: object) -> bool:
    if left is None or right is None or isinstance(left, bool) or isinstance(right, bool):
        return left == right
    try:
        return Decimal(str(left)) == Decimal(str(right))
    except Exception:
        return str(left) == str(right)


def _amount(value: object) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.replace(",", "").replace("$", "").strip()
        if not value:
            return None
    try:
        number = Decimal(str(value))
    except Exception:
        return None
    if not number.is_finite() or number <= 0 or number > _AMOUNT_LIMIT:
        return None
    return number


def _integer(value: object) -> int | None:
    if isinstance(value, str):
        if value.strip().lower() in {"none", "null", "n/a"}:
            return None
        text = value.strip()
        if not text.isdigit():
            return None
        value = int(text)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return None
    return value


def _and(labels: list[str]) -> str:
    if len(labels) == 1:
        return labels[0]
    return f"{', '.join(labels[:-1])} and {labels[-1]}"

