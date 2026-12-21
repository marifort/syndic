#!/usr/bin/env python3
"""Record one row from a sentence.

The lab screen posts the sentence and the connector name. The model fills in
the columns on that connector's write, then this module calls that write's
tool. The call carries Alice's exchanged token and this workload's SPIFFE JWT.
The model receives neither. The first call returns the fields and waits.
After the person approves, the gateway writes the row with a Vault credential
and revokes it first.
"""
from __future__ import annotations

import json
import os
import re
from urllib import error, request

from gateway.connectors import Connector, ConnectorError, connector_to_record
from gateway.record import coerce, field_schema, json_prompt, json_values, role_for
from gateway.rules import fill_template
from gateway.spiffe import fetch_svid
from gateway.web import exchange, mcp, post_json, tool_payload

_pending: dict[str, dict] = {}

OLLAMA = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen2.5:7b")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
PERSON = ("alice", ["accounts-payable"])


def parse_json_object(text: str) -> dict | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        doc = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    return doc if isinstance(doc, dict) else None


def model_fields(prompt: str, connector: Connector) -> tuple[dict | None, str, str]:
    """Ask the model for the column values. The screen calls the record tool afterward."""
    write = connector.write
    if write is None:
        return None, f"{connector.name} does not record a row", ""
    body = json.dumps({
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": json_prompt(connector.noun, write)},
            {"role": "user", "content": prompt},
        ],
        "format": field_schema(write),
        "stream": False,
        "options": {"temperature": 0},
    }).encode()
    req = request.Request(f"{OLLAMA}/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=180) as resp:
            doc = json.loads(resp.read().decode())
    except error.URLError as exc:
        return None, f"The model did not answer ({exc}). Nothing was written.", ""
    text = str((doc.get("message") or {}).get("content") or "").strip()
    parsed = parse_json_object(text)
    if not isinstance(parsed, dict):
        return None, text or "The model did not return fields. Nothing was written.", ""
    return parsed, f"The model filled in the fields. This screen called {write.tool}.", "json"


def blank(connector: Connector, prompt: str, headline: str, ledger: str, note: str = "", extracted: dict | None = None) -> dict:
    return {
        "prompt": prompt,
        "headline": headline,
        "recorded": False,
        "noun": connector.noun,
        "record": connector.name,
        "person": PERSON[0],
        "agent": "ap-agent",
        "facts": [],
        "extracted": extracted or {},
        "authorization": "",
        "ledger": ledger,
        "note": note,
        "asked": f"Sent by {PERSON[0]} through the AP agent",
    }


def present(connector: Connector, prompt: str, spiffe_id: str, note: str, extracted: dict, body: dict) -> dict:
    write = connector.write
    short = spiffe_id.rstrip("/").split("/")[-1] or "ap-agent"
    recorded = bool(body.get("recorded"))
    pending = bool(body.get("pending"))
    reason = str(body.get("reason") or "")
    shown = {}
    if write is not None:
        for column in write.columns:
            if column.name in body:
                shown[column.name] = body.get(column.name)
            elif column.name in extracted:
                shown[column.name] = extracted.get(column.name)
    headline = reason or "Nothing was written"
    if pending:
        headline = "Approve these fields before the row is written"
    elif recorded and write is not None:
        headline = fill_template(write.headline, shown) or headline
    ledger = "Row written. Credential revoked before the result returned."
    if pending:
        ledger = "Not contacted. The write is waiting for approval."
    elif not recorded:
        ledger = f"{reason or 'Nothing was written'}. Credential revoked before the result returned."
    tool = "" if write is None else write.tool
    role = "" if write is None else role_for(write)
    return {
        "prompt": prompt,
        "headline": headline,
        "recorded": recorded,
        "noun": connector.noun,
        "record": connector.name,
        "person": PERSON[0],
        "agent": short,
        "facts": _facts(connector, shown, tool, spiffe_id, "Not minted. Waiting for approval." if pending else role),
        "extracted": extracted,
        "authorization": str(body.get("authorization") or ""),
        "ledger": ledger,
        "note": note,
        "asked": f"Sent by {PERSON[0]} through the AP agent",
        "pending": pending,
        "approval_id": str(body.get("approval_id") or ""),
        "expires_in": body.get("expires_in") or "",
    }


def _facts(connector: Connector, shown: dict, tool: str, spiffe_id: str, role: str) -> list[dict]:
    write = connector.write
    facts = []
    if write is not None:
        for column in write.columns:
            value = shown.get(column.name)
            if value is None or value == "":
                text = "not assigned" if column.assign else "none"
            else:
                text = str(value)
            facts.append({"label": column.label, "value": text})
    facts.extend([
        {"label": "Tool", "value": tool},
        {"label": "Workload", "value": spiffe_id},
        {"label": "Credential", "value": role if str(role).startswith("Not minted") else f"Vault role {role}, revoked before this result"},
    ])
    return facts


def record(prompt: str, name: str = "", user: str = "", groups: list[str] | None = None, assertion: str | None = None) -> dict:
    connector = connector_to_record(name)
    write = connector.write
    if write is None:
        raise ConnectorError(f"{connector.name} does not record a row")
    raw, note, _kind = model_fields(prompt, connector)
    if raw is None:
        return blank(connector, prompt, "Nothing was written", "Not contacted. The ledger was not opened.", note)
    arguments, problem = coerce(write, raw)
    if arguments is None:
        return blank(connector, prompt, "Nothing was written", "Not contacted. The ledger was not opened.", problem or note, raw)
    arguments = json_values(arguments)
    try:
        person = (user, groups) if user and groups else PERSON
        token, spiffe_id, reason, _hops = exchange(person[0], person[1], assertion)
    except Exception as exc:  # noqa: BLE001
        return blank(connector, prompt, "No tool token", str(exc), note, arguments)
    if token is None:
        return blank(connector, prompt, "No tool token", "Not contacted. The model was not given a token.", reason or "exchange refused", arguments)
    post_json(f"{os.environ.get('GATEWAY_URL', 'http://gateway:9090').rstrip('/')}/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {},
    })
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    _status, doc = mcp("tools/call", token, svid, {"name": write.tool, "arguments": arguments}, 2)
    payload, err, _hops = tool_payload(doc)
    if err or payload is None:
        refused = blank(connector, prompt, "The ledger call was refused", "Not written.", note, arguments)
        refused["facts"] = [
            {"label": "Tool", "value": write.tool},
            {"label": "Workload", "value": spiffe_id},
            {"label": "Credential", "value": "Not minted."},
        ]
        refused["authorization"] = err or f"{write.tool} failed"
        return refused
    shown = present(connector, prompt, spiffe_id, note, arguments, payload)
    if payload.get("pending") and payload.get("approval_id"):
        _pending[str(payload["approval_id"])] = {
            "token": token,
            "svid": svid,
            "arguments": arguments,
            "connector": connector.name,
            "prompt": prompt,
            "note": note,
            "tool": write.tool,
            "spiffe_id": spiffe_id,
        }
        shown["note"] = (note + " The person must approve these fields. The model cannot approve.").strip()
    return shown


def confirm(approval_id: str, deny: bool = False) -> dict:
    held = _pending.get(approval_id)
    if held is None:
        raise ConnectorError("approval is unknown")
    connector = connector_to_record(held["connector"])
    arguments = dict(held["arguments"])
    arguments["approval_id"] = approval_id
    if deny:
        arguments["deny"] = True
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    held["svid"] = svid
    _status, doc = mcp("tools/call", held["token"], svid, {"name": held["tool"], "arguments": arguments}, 3)
    payload, err, _hops = tool_payload(doc)
    if deny:
        _pending.pop(approval_id, None)
        refused = blank(connector, held["prompt"], "The person denied this write", "Not written.", held["note"], held["arguments"])
        refused["authorization"] = err or "denied"
        return refused
    if err or payload is None:
        refused = blank(connector, held["prompt"], "The ledger call was refused", "Not written.", held["note"], held["arguments"])
        refused["authorization"] = err or f"{held['tool']} failed"
        refused["approval_id"] = approval_id
        return refused
    shown = present(connector, held["prompt"], held["spiffe_id"], held["note"], held["arguments"], payload)
    shown["replay_of"] = approval_id
    return shown


def replay(approval_id: str) -> dict:
    held = _pending.get(approval_id)
    if held is None:
        raise ConnectorError("approval is unknown")
    connector = connector_to_record(held["connector"])
    arguments = dict(held["arguments"])
    arguments["approval_id"] = approval_id
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    _status, doc = mcp("tools/call", held["token"], svid, {"name": held["tool"], "arguments": arguments}, 4)
    payload, err, _hops = tool_payload(doc)
    refused = blank(
        connector, held["prompt"], "The replayed write was refused", "Not written.",
        "The same write token was presented again.", held["arguments"],
    )
    refused["authorization"] = err or (payload or {}).get("reason") or "replay refused"
    refused["replay"] = True
    return refused
