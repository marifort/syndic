#!/usr/bin/env python3
"""Record an invoice from a sentence.

The lab screen posts the sentence to this module. The model fills in one
invoice, then this module calls the gateway's record_invoice tool. The call
carries Alice's exchanged token and this workload's SPIFFE JWT. The model
receives neither. The gateway writes the row with a Vault credential and
revokes it first.
"""
from __future__ import annotations

import json
import os
import re
from decimal import Decimal
from urllib import error, request

from gateway.spiffe import fetch_svid
from gateway.web import exchange, mcp, post_json, tool_payload

OLLAMA = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen2.5:7b")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RECORD_ROLE = os.environ.get("VAULT_RECORD_ROLE", "ap-invoice-record")
PERSON = ("alice", ["accounts-payable"])
SYSTEM = (
    "You record one accounts-payable invoice by calling the tool record_invoice exactly once. "
    "Use only facts written in the clerk's sentence. "
    "vendor is the vendor name. amount is a number, without a currency sign. "
    "po_id is the purchase order number, or null when the sentence has no purchase order. "
    "invoice_id is the invoice number when the sentence gives one, otherwise null. "
    "Do not invent a vendor, an amount, a purchase order, or an invoice number. "
    "If the sentence has no vendor or no amount, do not call the tool. "
    "Reply with one sentence that says what is missing."
)
TOOLS = [{
    "type": "function",
    "function": {
        "name": "record_invoice",
        "description": "Insert one invoice into the ledger. Does not send a payment.",
        "parameters": {
            "type": "object",
            "properties": {
                "vendor": {"type": "string"},
                "amount": {"type": "number"},
                "po_id": {"type": "integer"},
                "invoice_id": {"type": "integer"},
            },
            "required": ["vendor", "amount"],
        },
    },
}]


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


def model_fields(prompt: str) -> tuple[dict | None, str, str]:
    body = json.dumps({
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "tools": TOOLS,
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
    if calls and isinstance(calls, list):
        function = (calls[0].get("function") or calls[0]) if isinstance(calls[0], dict) else {}
        name = str(function.get("name") or "")
        if name != "record_invoice":
            return None, f"The model called {name or 'another tool'}. Nothing was written.", ""
        arguments = function.get("arguments") or {}
        if isinstance(arguments, str):
            arguments = parse_json_object(arguments) or {}
        if not isinstance(arguments, dict):
            return None, "The model did not return invoice fields. Nothing was written.", ""
        return arguments, "The model called record_invoice.", "tool"
    text = str(message.get("content") or "").strip()
    parsed = parse_json_object(text)
    if parsed and (parsed.get("vendor") or parsed.get("amount") not in {None, ""}):
        return parsed, "The model returned the fields. This screen called record_invoice.", "json"
    return None, text or "The model did not call record_invoice. Nothing was written.", ""


def coerce_amount(value: object) -> int | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if value > 0 else None
    if isinstance(value, str):
        cleaned = value.replace(",", "").replace("$", "").strip()
        if not cleaned:
            return None
        try:
            number: int | float = float(cleaned) if "." in cleaned else int(cleaned)
        except ValueError:
            return None
        return number if number > 0 else None
    return None


def coerce_id(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, str) and value.strip().lower() in {"none", "null", "n/a"}:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return None
    return value


def arguments_from(raw: dict) -> tuple[dict | None, str | None]:
    vendor = str(raw.get("vendor") or "").strip()
    amount = coerce_amount(raw.get("amount"))
    if not vendor or amount is None:
        missing = str(raw.get("error") or "").strip()
        return None, missing or "The model did not give a vendor and an amount. Nothing was written."
    arguments: dict = {"vendor": vendor, "amount": amount}
    if "po_id" in raw and raw.get("po_id") not in {None, ""}:
        po_id = coerce_id(raw.get("po_id"))
        if po_id is None:
            return None, "The purchase order was not a number. Nothing was written."
        arguments["po_id"] = po_id
    if "invoice_id" in raw and raw.get("invoice_id") not in {None, ""}:
        invoice_id = coerce_id(raw.get("invoice_id"))
        if invoice_id is None:
            return None, "The invoice number was not a number. Nothing was written."
        arguments["invoice_id"] = invoice_id
    return arguments, None


def blank(prompt: str, headline: str, ledger: str, note: str = "", extracted: dict | None = None) -> dict:
    return {
        "prompt": prompt,
        "headline": headline,
        "recorded": False,
        "person": PERSON[0],
        "agent": "ap-agent",
        "facts": [],
        "extracted": extracted or {},
        "authorization": "",
        "ledger": ledger,
        "note": note,
        "asked": f"Sent by {PERSON[0]} through the AP agent",
    }


def present(prompt: str, spiffe_id: str, note: str, extracted: dict, body: dict) -> dict:
    short = spiffe_id.rstrip("/").split("/")[-1] or "ap-agent"
    recorded = bool(body.get("recorded"))
    reason = str(body.get("reason") or "")
    invoice_id = body.get("invoice_id")
    po_id = body.get("po_id")
    headline = f"Invoice {invoice_id} recorded" if recorded and invoice_id else (reason or "Nothing was written")
    ledger = "Row written. Credential revoked before the result returned."
    if not recorded:
        ledger = f"{reason or 'Nothing was written'}. Credential revoked before the result returned."
    return {
        "prompt": prompt,
        "headline": headline,
        "recorded": recorded,
        "person": PERSON[0],
        "agent": short,
        "facts": [
            {"label": "Vendor", "value": str(body.get("vendor") or extracted.get("vendor") or "")},
            {"label": "Amount", "value": str(body.get("amount") or extracted.get("amount") or "")},
            {"label": "Purchase order", "value": "none" if po_id in {None, ""} else str(po_id)},
            {"label": "Invoice", "value": str(invoice_id) if invoice_id else "not assigned"},
            {"label": "Tool", "value": "record_invoice"},
            {"label": "Workload", "value": spiffe_id},
            {"label": "Credential", "value": f"Vault role {RECORD_ROLE}, revoked before this result"},
        ],
        "extracted": extracted,
        "authorization": str(body.get("authorization") or ""),
        "ledger": ledger,
        "note": note,
        "asked": f"Sent by {PERSON[0]} through the AP agent",
    }


def record(prompt: str) -> dict:
    raw, note, _kind = model_fields(prompt)
    if raw is None:
        return blank(prompt, "Nothing was written", "Not contacted. The ledger was not opened.", note)
    arguments, problem = arguments_from(raw)
    if arguments is None:
        return blank(prompt, "Nothing was written", "Not contacted. The ledger was not opened.", problem or note, raw)
    try:
        token, spiffe_id, reason, _hops = exchange(*PERSON)
    except Exception as exc:  # noqa: BLE001
        return blank(prompt, "No tool token", str(exc), note, arguments)
    if token is None:
        return blank(prompt, "No tool token", "Not contacted. The model was not given a token.", reason or "exchange refused", arguments)
    post_json(f"{os.environ.get('GATEWAY_URL', 'http://gateway:9090').rstrip('/')}/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {},
    })
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    _status, doc = mcp("tools/call", token, svid, {"name": "record_invoice", "arguments": arguments}, 2)
    payload, err, _hops = tool_payload(doc)
    if err or payload is None:
        refused = blank(prompt, "The ledger call was refused", "Not written.", note, arguments)
        refused["facts"] = [
            {"label": "Tool", "value": "record_invoice"},
            {"label": "Workload", "value": spiffe_id},
            {"label": "Credential", "value": "Not minted."},
        ]
        refused["authorization"] = err or "record_invoice failed"
        return refused
    shown = dict(arguments)
    if payload.get("amount") is not None:
        shown["amount"] = str(Decimal(str(payload["amount"])))
    return present(prompt, spiffe_id, note, shown, payload)
