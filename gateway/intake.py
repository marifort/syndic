#!/usr/bin/env python3
"""Record one row from a sentence.

The lab screen posts the sentence and the connector name. The model fills in
the columns on that connector's write, then this module calls that write's
tool. The call carries Alice's exchanged token and this workload's SPIFFE JWT.
The model receives neither. The gateway writes the row with a Vault credential
and revokes it first.
"""
from __future__ import annotations

import json
import os
import re
from urllib import error, request

from gateway.connectors import Connector, ConnectorError, connector_to_record
from gateway.record import coerce, json_values, prompt_for, role_for, tool_schema
from gateway.rules import fill_template
from gateway.spiffe import fetch_svid
from gateway.web import exchange, mcp, post_json, tool_payload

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
    write = connector.write
    if write is None:
        return None, f"{connector.name} does not record a row", ""
    body = json.dumps({
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": prompt_for(connector.noun, write)},
            {"role": "user", "content": prompt},
        ],
        "tools": [{
            "type": "function",
            "function": {
                "name": write.tool,
                "description": write.description,
                "parameters": tool_schema(write),
            },
        }],
        "stream": False,
        "options": {"temperature": 0},
    }).encode()
    req = request.Request(f"{OLLAMA}/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=180) as resp:
            doc = json.loads(resp.read().decode())
    except error.URLError as exc:
        return None, f"The model did not answer ({exc}). Nothing was written.", ""
    message = doc.get("message") or {}
    calls = message.get("tool_calls") or []
    if calls:
        call = calls[0].get("function") or {}
        name = str(call.get("name") or "")
        if name != write.tool:
            return None, f"The model called {name or 'another tool'}. Nothing was written.", ""
        arguments = call.get("arguments")
        if isinstance(arguments, str):
            arguments = parse_json_object(arguments)
        if not isinstance(arguments, dict):
            return None, "The model did not return fields. Nothing was written.", ""
        return arguments, f"The model called {write.tool}.", "tool"
    text = str(message.get("content") or "").strip()
    parsed = parse_json_object(text)
    if parsed and _has_required(write, parsed):
        return parsed, f"The model returned the fields. This screen called {write.tool}.", "json"
    return None, text or f"The model did not call {write.tool}. Nothing was written.", ""


def _has_required(write, raw: dict) -> bool:
    return any(raw.get(column.name) not in {None, ""} for column in write.columns if column.required)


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
    reason = str(body.get("reason") or "")
    shown = {}
    if write is not None:
        for column in write.columns:
            if column.name in body:
                shown[column.name] = body.get(column.name)
            elif column.name in extracted:
                shown[column.name] = extracted.get(column.name)
    headline = reason or "Nothing was written"
    if recorded and write is not None:
        headline = fill_template(write.headline, shown) or headline
    ledger = "Row written. Credential revoked before the result returned."
    if not recorded:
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
        "facts": _facts(connector, shown, tool, spiffe_id, role),
        "extracted": extracted,
        "authorization": str(body.get("authorization") or ""),
        "ledger": ledger,
        "note": note,
        "asked": f"Sent by {PERSON[0]} through the AP agent",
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
        {"label": "Credential", "value": f"Vault role {role}, revoked before this result"},
    ])
    return facts


def record(prompt: str, name: str = "") -> dict:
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
        token, spiffe_id, reason, _hops = exchange(*PERSON)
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
    return present(connector, prompt, spiffe_id, note, arguments, payload)
