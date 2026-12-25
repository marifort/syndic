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
from gateway.web import exchange, mcp, post_json, tool_payload, trace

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


def blank(
    connector: Connector,
    prompt: str,
    headline: str,
    ledger: str,
    note: str = "",
    extracted: dict | None = None,
    hops: list | None = None,
    person: str = "",
) -> dict:
    shown = person or PERSON[0]
    return {
        "prompt": prompt,
        "headline": headline,
        "recorded": False,
        "noun": connector.noun,
        "record": connector.name,
        "person": shown,
        "agent": "ap-agent",
        "facts": [],
        "extracted": extracted or {},
        "authorization": "",
        "ledger": ledger,
        "note": note,
        "asked": f"Sent by {shown} through the AP agent",
        "hops": hops or [],
    }


def present(
    connector: Connector,
    prompt: str,
    spiffe_id: str,
    note: str,
    extracted: dict,
    body: dict,
    hops: list | None = None,
    person: str = "",
) -> dict:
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
    who = person or PERSON[0]
    return {
        "prompt": prompt,
        "headline": headline,
        "recorded": recorded,
        "noun": connector.noun,
        "record": connector.name,
        "person": who,
        "agent": short,
        "facts": _facts(connector, shown, tool, spiffe_id, "Not minted. Waiting for approval." if pending else role),
        "extracted": extracted,
        "authorization": str(body.get("authorization") or ""),
        "ledger": ledger,
        "note": note,
        "asked": f"Sent by {who} through the AP agent",
        "pending": pending,
        "approval_id": str(body.get("approval_id") or ""),
        "expires_in": body.get("expires_in") or "",
        "hops": hops or [],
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


def _caller(user: str, groups: list[str] | None) -> tuple[str, list[str], str]:
    person = (user, groups) if user and groups else PERSON
    role = person[1][0] if person[1] else "accounts-payable"
    return person[0], list(person[1]), role


def _tool_hops(
    hops: list,
    user: str,
    role: str,
    tool: str,
    spiffe_id: str,
    status: int,
    tool_hops: list,
) -> None:
    if status == 200:
        hops.append(trace(
            "token", user, role, "on-behalf-of", "mcp", "allow",
            f"{tool} on the resource door POST /mcp. Bearer token audience syndic. Workload JWT matched act.",
            spiffe_id,
        ))
    hops.extend(tool_hops)


def record(prompt: str, name: str = "", user: str = "", groups: list[str] | None = None, assertion: str | None = None) -> dict:
    connector = connector_to_record(name)
    write = connector.write
    if write is None:
        raise ConnectorError(f"{connector.name} does not record a row")
    person_id, person_groups, role = _caller(user, groups)
    hops = [trace("request", person_id, role, "record", "prompt", "allow", prompt)]
    raw, note, _kind = model_fields(prompt, connector)
    if raw is None:
        hops.append(trace(
            "model", person_id, role, "fields", write.tool, "deny",
            note or "The model did not return fields. Nothing was written.",
        ))
        return blank(
            connector, prompt, "Nothing was written", "Not contacted. The ledger was not opened.",
            note, hops=hops, person=person_id,
        )
    hops.append(trace(
        "model", person_id, role, "fields", write.tool, "allow",
        f"The model filled in the fields. This screen called {write.tool}. It did not receive the token or the workload JWT.",
    ))
    arguments, problem = coerce(write, raw)
    if arguments is None:
        hops.append(trace(
            "model", person_id, role, "fields", write.tool, "deny",
            problem or "The fields were refused. Nothing was written.",
        ))
        return blank(
            connector, prompt, "Nothing was written", "Not contacted. The ledger was not opened.",
            problem or note, raw, hops, person_id,
        )
    arguments = json_values(arguments)
    hops.append(trace(
        "token", person_id, role, "assertion", GATEWAY_AUDIENCE, "allow",
        f"Person token for the front door. Audience {GATEWAY_AUDIENCE}. The agent does not keep it.",
    ))
    try:
        token, spiffe_id, reason, exchange_hops = exchange(person_id, person_groups, assertion)
    except Exception as exc:  # noqa: BLE001
        hops.append(trace("spire", person_id, role, "jwt-svid", "ap-agent", "error", str(exc)))
        return blank(connector, prompt, "No tool token", str(exc), note, arguments, hops, person_id)
    hops.append(trace(
        "spire", person_id, role, "jwt-svid", spiffe_id, "allow",
        f"AP agent fetched a workload JWT for audience {GATEWAY_AUDIENCE}", spiffe_id,
    ))
    hops.extend(exchange_hops)
    if token is None:
        return blank(
            connector, prompt, "No tool token", "Not contacted. The model was not given a token.",
            reason or "exchange refused", arguments, hops, person_id,
        )
    post_json(f"{os.environ.get('GATEWAY_URL', 'http://gateway:9090').rstrip('/')}/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {},
    })
    hops.append(trace("initialize", person_id, role, "none", "mcp", "allow", "initialize does not check either token", spiffe_id))
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    hops.append(trace(
        "spire", person_id, role, "jwt-svid", spiffe_id, "allow",
        f"AP agent fetched a fresh workload JWT for the MCP call. Audience {GATEWAY_AUDIENCE}", spiffe_id,
    ))
    status, doc = mcp("tools/call", token, svid, {"name": write.tool, "arguments": arguments}, 2)
    payload, err, tool_hops = tool_payload(doc)
    _tool_hops(hops, person_id, role, write.tool, spiffe_id, status, tool_hops)
    if err or payload is None:
        refused = blank(connector, prompt, "The ledger call was refused", "Not written.", note, arguments, hops, person_id)
        refused["facts"] = [
            {"label": "Tool", "value": write.tool},
            {"label": "Workload", "value": spiffe_id},
            {"label": "Credential", "value": "Not minted."},
        ]
        refused["authorization"] = err or f"{write.tool} failed"
        return refused
    shown = present(connector, prompt, spiffe_id, note, arguments, payload, hops, person_id)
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
            "hops": hops,
            "person": person_id,
            "role": role,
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
    person_id = str(held.get("person") or PERSON[0])
    role = str(held.get("role") or PERSON[1][0])
    hops = list(held.get("hops") or [])
    if deny:
        arguments["deny"] = True
        hops.append(trace(
            "approval", person_id, role, "denied", held["tool"], "deny",
            "The person denied these fields. Nothing was written.",
        ))
    else:
        hops.append(trace(
            "approval", person_id, role, "approved", held["tool"], "allow",
            "The person approved these exact fields.",
        ))
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    held["svid"] = svid
    hops.append(trace(
        "spire", person_id, role, "jwt-svid", held["spiffe_id"], "allow",
        f"AP agent fetched a fresh workload JWT for the MCP call. Audience {GATEWAY_AUDIENCE}",
        held["spiffe_id"],
    ))
    status, doc = mcp("tools/call", held["token"], svid, {"name": held["tool"], "arguments": arguments}, 3)
    payload, err, tool_hops = tool_payload(doc)
    _tool_hops(hops, person_id, role, held["tool"], held["spiffe_id"], status, tool_hops)
    held["hops"] = hops
    if deny:
        _pending.pop(approval_id, None)
        refused = blank(
            connector, held["prompt"], "The person denied this write", "Not written.",
            held["note"], held["arguments"], hops, person_id,
        )
        refused["authorization"] = err or "denied"
        return refused
    if err or payload is None:
        refused = blank(
            connector, held["prompt"], "The ledger call was refused", "Not written.",
            held["note"], held["arguments"], hops, person_id,
        )
        refused["authorization"] = err or f"{held['tool']} failed"
        refused["approval_id"] = approval_id
        return refused
    shown = present(connector, held["prompt"], held["spiffe_id"], held["note"], held["arguments"], payload, hops, person_id)
    shown["replay_of"] = approval_id
    return shown


def replay(approval_id: str) -> dict:
    held = _pending.get(approval_id)
    if held is None:
        raise ConnectorError("approval is unknown")
    connector = connector_to_record(held["connector"])
    arguments = dict(held["arguments"])
    arguments["approval_id"] = approval_id
    person_id = str(held.get("person") or PERSON[0])
    role = str(held.get("role") or PERSON[1][0])
    hops = list(held.get("hops") or [])
    hops.append(trace(
        "approval", person_id, role, "replay", held["tool"], "deny",
        "The same write token was presented again.",
    ))
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    hops.append(trace(
        "spire", person_id, role, "jwt-svid", held["spiffe_id"], "allow",
        f"AP agent fetched a fresh workload JWT for the MCP call. Audience {GATEWAY_AUDIENCE}",
        held["spiffe_id"],
    ))
    status, doc = mcp("tools/call", held["token"], svid, {"name": held["tool"], "arguments": arguments}, 4)
    payload, err, tool_hops = tool_payload(doc)
    _tool_hops(hops, person_id, role, held["tool"], held["spiffe_id"], status, tool_hops)
    refused = blank(
        connector, held["prompt"], "The replayed write was refused", "Not written.",
        "The same write token was presented again.", held["arguments"], hops, person_id,
    )
    refused["authorization"] = err or (payload or {}).get("reason") or "replay refused"
    refused["replay"] = True
    return refused
