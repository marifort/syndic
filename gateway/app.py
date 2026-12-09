#!/usr/bin/env python3
"""Syndic gateway.

POST /oauth/token exchanges a person's assertion and the caller JWT-SVID.
OpenFGA must allow that person, through that workload, to enter.
POST /mcp is the tool door. match_invoice reads the ledger through a Vault
role, evaluates the published rule, and revokes the role before returning.
record_invoice inserts one invoice through a separate Vault role and revokes
that role before returning. It does not pay the invoice.
"""
from __future__ import annotations

import json
import os
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request

import jwt
import psycopg

from gateway.connectors import ConnectorError, PredicateError, compile_query, connector_for
from gateway.fga import decide
from gateway.product import snapshot
from gateway.rules import evaluate, fill_template, load_rules, passages_for, read_rules, RuleLoadError
from gateway.spiffe import fetch_svid, verify_workload
from gateway.tokens import (
    TOKEN_EXCHANGE,
    actor_matches,
    authorize_exchange,
    issue_obo,
    read_subject_token,
    verify_obo,
)

VAULT_ADDR = os.environ["VAULT_ADDR"].rstrip("/")
PGHOST = os.environ.get("PGHOST", "postgres")
PGPORT = int(os.environ.get("PGPORT", "5432"))
PGDATABASE = os.environ.get("PGDATABASE", "payables")
IDP_SECRET = os.environ["IDP_JWT_SECRET"]
OBO_SECRET = os.environ["OBO_JWT_SECRET"]
AUDIT_PATH = Path(os.environ.get("AUDIT_PATH", "/opt/app/state/audit.jsonl"))
ROLE_PATH = Path(os.environ.get("ROLE_PATH", "/opt/app/state/last_role.txt"))
JWKS_PATH = Path(os.environ.get("JWKS_PATH", "/opt/app/state/jwks.json"))
PAYROLL_PATH = Path(os.environ.get("PAYROLL_PATH", "/opt/app/corpus/payroll/staff-pay.md"))
TRUST_DOMAIN = os.environ.get("TRUST_DOMAIN", "syndic.example")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RESOURCE_AUDIENCE = os.environ.get("RESOURCE_AUDIENCE", "syndic")
VAULT_AUDIENCE = os.environ.get("VAULT_AUDIENCE", "vault.syndic.example")
GATEWAY_ID = os.environ.get("GATEWAY_SPIFFE_ID", f"spiffe://{TRUST_DOMAIN}/workload/pay-gateway")
RECORD_ROLE = os.environ.get("VAULT_RECORD_ROLE", "ap-invoice-record")
CANARY = "compensation figures"

RULES = load_rules()
_keys: dict[str, jwt.PyJWK] = {}


def load_keys() -> None:
    doc = json.loads(JWKS_PATH.read_text())
    _keys.clear()
    for entry in doc.get("keys", []):
        if entry.get("use") == "jwt-svid":
            _keys[entry["kid"]] = jwt.PyJWK(entry)


def role_of(claims: dict) -> str:
    groups = claims.get("groups") or []
    if isinstance(groups, list) and groups:
        return str(groups[0])
    return ""


def hop(name: str, user: str, role: str, permission: str, obj: str, decision: str, detail: str, actor: str = "") -> dict:
    item = {
        "hop": name,
        "user": user,
        "role": role,
        "permission": permission,
        "object": obj,
        "decision": decision,
        "detail": detail,
    }
    if actor:
        item["actor"] = actor
    return item


def audit(record: dict) -> None:
    record["ts"] = time.time()
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_PATH.open("a") as handle:
        handle.write(json.dumps(record, default=str) + "\n")


def tool_list() -> list[dict]:
    tools = [
        {
            "name": "search_policy",
            "description": "Return the published clause for a question. Payroll is not opened.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "rule": {"type": "string"},
                },
                "required": ["query"],
            },
        },
        {
            "name": "list_decisions",
            "description": "Read the decision log. For the access group.",
            "inputSchema": {"type": "object", "properties": {}},
        },
    ]
    for rule in RULES.values():
        connector = connector_for(str(rule["record"]))
        names = ", ".join(column.name for column in connector.identify)
        tools.append({
            "name": rule["tool"],
            "description": (
                f"Evaluate rule {rule['id']} version {rule['version']} for each {connector.name} the filter names. "
                f"where may use {names}. One flag per row. Values come from the ledger."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "where": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "column": {"type": "string"},
                                "op": {"type": "string"},
                                "value": {},
                            },
                            "required": ["column", "op", "value"],
                        },
                    },
                    connector.argument: {"type": "integer"},
                },
            },
        })
    tools.append({
        "name": "record_invoice",
        "description": "Insert one invoice. The vendor must already be in the ledger. A purchase order, when given, must belong to that vendor. This does not pay the invoice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vendor": {"type": "string"},
                "amount": {"type": "number"},
                "po_id": {"type": "integer"},
                "invoice_id": {"type": "integer"},
            },
            "required": ["vendor", "amount"],
        },
    })
    return tools


def vault_login(svid: str) -> str:
    role = os.environ.get("VAULT_LOGIN_ROLE", "pay-gateway")
    body = json.dumps({"role": role, "jwt": svid}).encode()
    req = request.Request(f"{VAULT_ADDR}/v1/auth/jwt/login", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=5) as resp:
            doc = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        raise RuntimeError(f"vault login failed: {exc.read().decode(errors='replace')}") from exc
    return doc["auth"]["client_token"]


def vault_creds(token: str, role: str = "ap-invoice-match") -> tuple[str, str, str]:
    req = request.Request(f"{VAULT_ADDR}/v1/database/creds/{role}", headers={"X-Vault-Token": token})
    try:
        with request.urlopen(req, timeout=8) as resp:
            doc = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        raise RuntimeError(f"vault creds failed: {exc.read().decode(errors='replace')}") from exc
    return doc["data"]["username"], doc["data"]["password"], doc["lease_id"]


def vault_revoke(token: str, lease_id: str) -> None:
    body = json.dumps({"lease_id": lease_id}).encode()
    req = request.Request(
        f"{VAULT_ADDR}/v1/sys/leases/revoke", data=body,
        headers={"X-Vault-Token": token, "Content-Type": "application/json"}, method="PUT",
    )
    try:
        with request.urlopen(req, timeout=8) as resp:
            resp.read()
    except error.HTTPError as exc:
        raise RuntimeError(f"revoke failed: {exc.read().decode(errors='replace')}") from exc


def ledger_rows(username: str, password: str, sql: str, params: list, person: str) -> tuple[list[dict], str]:
    with psycopg.connect(
        host=PGHOST, port=PGPORT, dbname=PGDATABASE, user=username, password=password,
        connect_timeout=5, options="-c statement_timeout=3000",
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('application_name', %s, false)", (person,))
            seen = cur.fetchone()
            application_name = "" if seen is None else str(seen[0])
            cur.execute(sql, params)
            found = []
            for row in cur.fetchall():
                item = {}
                for desc, value in zip(cur.description, row):
                    item[desc.name] = str(value) if isinstance(value, Decimal) else value
                found.append(item)
            return found, application_name


def _decision_row(rule: dict, connector, row: dict) -> dict:
    decision = evaluate(rule, row)
    decision["headline"] = fill_template(
        rule["when_payable"] if decision["payable"] else rule["when_refused"],
        decision,
    )
    decision["facts"] = _row_facts(connector, decision)
    return decision


def _row_facts(connector, row: dict) -> list[dict]:
    facts = []
    for name in connector.fields:
        if name == connector.argument:
            continue
        value = row.get(name)
        shown = "none" if value is None or value == "" else str(value)
        facts.append({"label": connector.labels.get(name, name), "value": shown})
    return facts


def as_amount(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        amount = Decimal(str(value))
    except Exception:
        return None
    if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000000"):
        return None
    return amount


def as_optional_id(value: object, field: str) -> tuple[int | None, str | None]:
    if value is None:
        return None, None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return None, f"{field} must be an integer"
    return value, None


def write_invoice(username: str, password: str, person: str, vendor: str, amount: Decimal, po_id: int | None, invoice_id: int | None) -> dict:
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
            cur.execute("SELECT id, name FROM vendors WHERE lower(name) = lower(%s)", (vendor,))
            found = cur.fetchone()
            if found is None:
                return {"recorded": False, "reason": f"vendor {vendor} is not in the ledger", "application_name": application_name}
            vendor_id, vendor_name = int(found[0]), str(found[1])
            if po_id is not None:
                cur.execute("SELECT vendor_id FROM purchase_orders WHERE id = %s", (po_id,))
                po = cur.fetchone()
                if po is None:
                    return {"recorded": False, "reason": f"purchase order {po_id} is not in the ledger", "application_name": application_name}
                if int(po[0]) != vendor_id:
                    return {"recorded": False, "reason": f"purchase order {po_id} belongs to a different vendor", "application_name": application_name}
            chosen = invoice_id
            if chosen is None:
                cur.execute("SELECT pg_advisory_xact_lock(4410)")
                cur.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM invoices")
                chosen = int(cur.fetchone()[0])
            try:
                cur.execute(
                    "INSERT INTO invoices (id, vendor_id, po_id, amount) VALUES (%s, %s, %s, %s)",
                    (chosen, vendor_id, po_id, amount),
                )
            except psycopg.errors.UniqueViolation:
                conn.rollback()
                return {"recorded": False, "reason": f"invoice {chosen} is already in the ledger", "application_name": application_name}
            return {
                "recorded": True,
                "invoice_id": chosen,
                "vendor": vendor_name,
                "amount": str(amount),
                "po_id": po_id,
                "application_name": application_name,
            }


def reload_published() -> str | None:
    try:
        fresh = read_rules()
    except RuleLoadError as exc:
        return str(exc)
    if PAYROLL_PATH.exists():
        text = PAYROLL_PATH.read_text()
        if CANARY not in text:
            return "payroll canary missing"
        for rule in fresh.values():
            if CANARY in str(rule.get("cite") or "") or CANARY in str(rule.get("decline") or ""):
                return "a rule contains the payroll canary"
    RULES.clear()
    RULES.update(fresh)
    print(f"reloaded rules {_rule_names()}", flush=True)
    return None


def _rule_names() -> list[str]:
    return [f"{rule['id']}@{rule['version']}" for rule in RULES.values()]


def payroll_closed() -> None:
    text = PAYROLL_PATH.read_text()
    if CANARY not in text:
        raise SystemExit("payroll canary missing")
    for rule in RULES.values():
        if CANARY in rule["cite"] or CANARY in str(rule.get("decline") or ""):
            raise SystemExit("a rule contains the payroll canary")


def consulted_rules(named: str) -> tuple[list[dict] | None, str | None]:
    if not named:
        return list(RULES.values()), None
    chosen = [rule for rule in RULES.values() if rule["id"] == named]
    if not chosen:
        return None, f"unknown rule: {named}"
    return chosen, None


def corpora_of(rules: list[dict]) -> list[str]:
    found: list[str] = []
    for rule in rules:
        name = str(rule.get("corpus") or "")
        if name and name not in found:
            found.append(name)
    return found


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} {fmt % args}", flush=True)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send(200, {"status": "ok", "rules": sorted(rule["id"] for rule in RULES.values())})
            return
        if self.path == "/product":
            self._send(200, snapshot(RULES))
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/oauth/token":
            self._exchange()
            return
        if self.path == "/mcp":
            self._mcp()
            return
        if self.path == "/rules/reload":
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                self.rfile.read(length)
            err = reload_published()
            if err:
                self._send(400, {"error": err})
                return
            self._send(200, {"status": "ok", "rules": _rule_names()})
            return
        self._send(404, {"error": "not found"})

    def _exchange(self) -> None:
        payload, err = self._body()
        if err or payload is None:
            self._send(400, {"error": "invalid_request", "error_description": err or "body is not json"})
            return
        if payload.get("grant_type") != TOKEN_EXCHANGE:
            self._send(400, {"error": "unsupported_grant_type", "error_description": "grant_type must be token exchange"})
            return
        subject_token = str(payload.get("subject_token") or "")
        actor_token = str(payload.get("actor_token") or "")
        requested = str(payload.get("audience") or "")
        if not subject_token or not actor_token or not requested:
            self._send(400, {"error": "invalid_request", "error_description": "subject_token, actor_token, and audience are required"})
            return
        claims, subject_err = read_subject_token(subject_token, IDP_SECRET, OBO_SECRET, GATEWAY_AUDIENCE)
        if subject_err or claims is None:
            denied = hop("token", "", "", "assertion", "oauth/token", "deny", subject_err or "invalid subject token")
            self._send(400, {"error": "invalid_grant", "error_description": subject_err or "invalid subject token", "hops": [denied]})
            return
        subject = str(claims.get("sub") or "")
        role = role_of(claims)
        actor, work_err = verify_workload(actor_token, _keys, GATEWAY_AUDIENCE, TRUST_DOMAIN)
        if work_err or not actor:
            denied = hop("spire", subject, role, "jwt-svid", GATEWAY_AUDIENCE, "deny", work_err or "invalid actor token")
            self._send(400, {"error": "invalid_grant", "error_description": work_err or "invalid actor token", "hops": [denied]})
            return
        hops = [hop(
            "spire", subject, role, "jwt-svid", actor, "allow",
            f"Workload verified for audience {GATEWAY_AUDIENCE}", actor,
        )]
        reason = authorize_exchange(claims, actor, requested, resource_audience=RESOURCE_AUDIENCE)
        if reason:
            hops.append(hop("token", subject, role, "exchange", requested, "deny", reason, actor))
            self._refuse_exchange(subject, actor, role, reason, hops)
            return
        hops.append(hop(
            "token", subject, role, "exchange", requested, "allow",
            f"Assertion accepted. Audience {requested}. Actor {actor}", actor,
        ))
        allowed, fga_reason, fga_hops = decide(subject, actor, role, "asker", "executor", "allowed_group", "tool:console")
        hops.extend(fga_hops)
        if not allowed:
            self._refuse_exchange(subject, actor, role, fga_reason, hops)
            return
        groups = [str(item) for item in claims.get("groups") or []]
        token = issue_obo(subject, actor, groups, RESOURCE_AUDIENCE, OBO_SECRET)
        print(f"exchanged sub={subject} role={role} act={actor} aud={RESOURCE_AUDIENCE}", flush=True)
        self._send(200, {
            "access_token": token,
            "issued_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "token_type": "Bearer",
            "expires_in": 120,
            "hops": hops,
        })

    def _refuse_exchange(self, subject: str, actor: str, role: str, reason: str, hops: list[dict]) -> None:
        audit({
            "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": "console",
            "decision": "block", "payable": "not reached", "reason": reason,
            "authorization": reason, "vault_login": False, "ledger": "Not contacted. The model was not called.",
            "hops": hops,
        })
        print(f"exchange refused: {reason}", flush=True)
        self._send(400, {"error": "invalid_grant", "error_description": reason, "hops": hops})

    def _mcp(self) -> None:
        payload, err = self._body()
        if err or payload is None:
            self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": err or "body is not json"}})
            return
        method = str(payload.get("method") or "")
        msg_id = payload.get("id")
        if method == "initialize":
            self._send(200, {"jsonrpc": "2.0", "id": msg_id, "result": {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "syndic", "version": "0.4.0"},
            }})
            return
        if method not in {"tools/list", "tools/call"}:
            self._send(200, {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"unknown method: {method}"}})
            return
        obo, actor, auth_err = self._tool_auth()
        if auth_err or obo is None or actor is None:
            subject = None if obo is None else str(obo.get("sub"))
            role = "" if obo is None else role_of(obo)
            denied = [hop("token", subject or "", role, "on-behalf-of", "mcp", "deny", auth_err or "not an on-behalf-of token", actor or "")]
            self._block(subject, actor, role, auth_err or "not an on-behalf-of token", "", denied)
            self._send(403, {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32003, "message": auth_err or "not an on-behalf-of token", "data": {"hops": denied}}})
            return
        subject = str(obo["sub"])
        role = role_of(obo)
        if method == "tools/list":
            self._send(200, {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tool_list()}})
            return
        params = payload.get("params") or {}
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            arguments = {}
        if name == "search_policy":
            self._search(msg_id, subject, actor, role, arguments)
            return
        if name == "list_decisions":
            self._decisions(msg_id, subject, actor, role)
            return
        if name == "record_invoice":
            self._record(msg_id, subject, actor, role, arguments)
            return
        if name in RULES:
            self._match(msg_id, subject, actor, role, RULES[name], arguments)
            return
        self._block(subject, actor, role, f"unknown tool: {name}", name)
        self._tool_error(msg_id, f"unknown tool: {name}")

    def _tool_auth(self) -> tuple[dict | None, str | None, str | None]:
        header = self.headers.get("Authorization", "")
        workload = self.headers.get("X-Workload-SVID", "")
        if not header.startswith("Bearer ") or not workload:
            return None, None, "on-behalf-of token and workload SVID are both required"
        obo, obo_err = verify_obo(header.removeprefix("Bearer ").strip(), OBO_SECRET, RESOURCE_AUDIENCE)
        if obo_err or obo is None:
            return None, None, obo_err or "not an on-behalf-of token"
        actor, work_err = verify_workload(workload.strip(), _keys, GATEWAY_AUDIENCE, TRUST_DOMAIN)
        if work_err or not actor:
            return obo, actor, work_err or "invalid workload token"
        mismatch = actor_matches(obo, actor)
        if mismatch:
            return obo, actor, mismatch
        return obo, actor, None

    def _search(self, msg_id, subject: str, actor: str, role: str, arguments: dict) -> None:
        query = str(arguments.get("query") or "").strip()
        if not query or len(query) > 500:
            self._block(subject, actor, role, "query is required", "search_policy")
            self._tool_error(msg_id, "query is required")
            return
        consulted, unknown = consulted_rules(str(arguments.get("rule") or "").strip())
        if unknown or consulted is None:
            self._block(subject, actor, role, unknown or "unknown rule", "search_policy")
            self._tool_error(msg_id, unknown or "unknown rule")
            return
        tool_ok, tool_reason, tool_hops = decide(subject, actor, role, "asker", "executor", "allowed_group", "tool:search_policy")
        if not tool_ok:
            self._block(subject, actor, role, tool_reason, "search_policy", tool_hops)
            self._deny(msg_id, tool_reason, tool_hops)
            return
        payroll_ok, _payroll_reason, payroll_hops = decide(subject, actor, role, "reader", "reader_agent", "reader_group", "corpus:payroll", word="reader")
        hops = tool_hops + payroll_hops
        if payroll_ok:
            reason = "payroll reader is granted; refusing to open it from this tool"
            hops.append(hop("corpus", subject, role, "reader", "corpus:payroll", "deny", reason, actor))
            self._block(subject, actor, role, reason, "search_policy", hops)
            self._tool_error(msg_id, reason)
            return
        passages, decline = passages_for(consulted, query)
        matched = [rule for rule in consulted if rule["id"] in {item["source"] for item in passages}]
        reader_rules = matched or consulted
        reader_reasons = []
        for corpus in corpora_of(reader_rules):
            reader_ok, reader_reason, reader_hops = decide(
                subject, actor, role, "reader", "reader_agent", "reader_group", f"corpus:{corpus}", word="reader",
            )
            hops.extend(reader_hops)
            if not reader_ok:
                self._block(subject, actor, role, reader_reason, "search_policy", hops)
                self._deny(msg_id, reader_reason, hops)
                return
            reader_reasons.append(reader_reason)
        if CANARY in json.dumps(passages):
            self._tool_error(msg_id, "payroll text leaked")
            return
        reader_reason = ". ".join(reader_reasons)
        authorization = f"{tool_reason}. {reader_reason}. reader denied on corpus:payroll, so that file was not opened."
        shown = matched[0] if matched else consulted[0]
        hops.append(hop(
            "policy", subject, role, f"{shown['id']}@{shown['version']}", "search_policy", "allow",
            passages[0]["text"] if passages else decline, actor,
        ))
        body = {
            "passages": passages,
            "authorization": authorization,
            "payroll_opened": False,
            "rule_id": shown["id"] if len(passages) == 1 or not passages else "",
            "rule_version": shown["version"] if len(passages) == 1 or not passages else "",
            "user": subject,
            "role": role,
            "hops": hops,
        }
        if len(passages) == 1:
            body["rule_id"] = passages[0]["source"]
            body["rule_version"] = passages[0]["version"]
        if not passages:
            body["reason"] = decline
            body["rule_id"] = consulted[0]["id"] if len(consulted) == 1 else ""
            body["rule_version"] = consulted[0]["version"] if len(consulted) == 1 else ""
        audit({
            "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": "search_policy",
            "decision": "allow", "question": query, "authorization": authorization,
            "vault_login": False, "payroll_opened": False, "row_count": len(passages),
            "payable": "not evaluated" if not passages else "",
            "clause": passages[0]["text"] if passages else "",
            "rule_id": body.get("rule_id") or "",
            "ledger": "Not read.", "hops": hops,
        })
        print(f"search_policy passages={len(passages)} payroll_opened=false on behalf of {subject} role={role}", flush=True)
        self._tool_ok(msg_id, body)

    def _match(self, msg_id, subject: str, actor: str, role: str, rule: dict, arguments: dict) -> None:
        tool_ok, tool_reason, hops = decide(subject, actor, role, "asker", "executor", "allowed_group", f"tool:{rule['tool']}")
        if not tool_ok:
            self._block(subject, actor, role, tool_reason, rule["tool"], hops)
            self._deny(msg_id, tool_reason, hops)
            return
        try:
            connector = connector_for(str(rule["record"]))
        except ConnectorError as exc:
            self._tool_error(msg_id, str(exc))
            return
        key = arguments.get(connector.argument)
        has_key = isinstance(key, int) and not isinstance(key, bool) and key >= 1
        if connector.argument in arguments and not has_key:
            reason = f"{connector.argument} must be an integer"
            self._block(subject, actor, role, reason, rule["tool"], hops)
            self._tool_error(msg_id, reason)
            return
        try:
            sql, params, statement = compile_query(
                connector,
                arguments.get("where") if "where" in arguments else [],
                key if has_key else None,
            )
        except PredicateError as exc:
            reason = str(exc)
            self._block(subject, actor, role, reason, rule["tool"], hops)
            self._tool_error(msg_id, reason)
            return
        username = ""
        lease_id = ""
        vault_role = connector.vault_role
        try:
            _spiffe, svid = fetch_svid(VAULT_AUDIENCE)
            unverified = jwt.decode(svid, options={"verify_signature": False})
            if unverified.get("sub") != GATEWAY_ID:
                raise RuntimeError(f"gateway SVID is {unverified.get('sub')}")
            hops.append(hop(
                "spire", subject, role, "jwt-svid", GATEWAY_ID, "allow",
                f"Gateway workload JWT for audience {VAULT_AUDIENCE}", GATEWAY_ID,
            ))
            token = vault_login(svid)
            username, password, lease_id = vault_creds(token, vault_role)
            rows, application_name = ledger_rows(username, password, sql, params, subject)
            vault_revoke(token, lease_id)
            hops.append(hop(
                "vault", subject, vault_role, "SELECT", connector.tables, "allow",
                f"Session stamped {application_name}. Credential revoked before the result returned.", GATEWAY_ID,
            ))
        except Exception as exc:  # noqa: BLE001
            if username:
                ROLE_PATH.write_text(username + "\n")
            hops.append(hop("vault", subject, vault_role, "SELECT", "ledger", "error", str(exc), GATEWAY_ID))
            audit({
                "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": rule["tool"],
                "decision": "error", "reason": str(exc), "vault_login": True, "vault_role": vault_role,
                "lease_id": lease_id, "hops": hops,
            })
            print(f"error: {exc}", flush=True)
            self._tool_error(msg_id, str(exc), status=500)
            return
        if application_name != subject:
            self._tool_error(msg_id, "database session was not stamped with the person", status=500)
            return
        ROLE_PATH.write_text(username + "\n")
        decisions = [_decision_row(rule, connector, row) for row in rows]
        if decisions:
            reason_text = "; ".join(
                f"{item.get(connector.argument)} {'true' if item['payable'] else 'false'}" for item in decisions
            )
            hops.append(hop(
                "rule", subject, role, f"{rule['id']}@{rule['version']}", connector.name, "allow",
                f"{len(decisions)} rows. {reason_text}", actor,
            ))
            ledger = "Rows read. Credential revoked before the result returned."
            if len(decisions) == 1 and decisions[0]["reasons"]:
                ledger = "Row read. " + "; ".join(decisions[0]["reasons"]) + ". Credential revoked before the result returned."
            elif len(decisions) == 1:
                ledger = "Row read. Credential revoked before the result returned."
        else:
            ledger = "No row matched. Credential revoked."
            hops.append(hop("ledger", subject, vault_role, "SELECT", connector.name, "deny", ledger, GATEWAY_ID))
        body = {
            "found": bool(decisions),
            "row_count": len(decisions),
            "rows": decisions,
            "statement": statement,
            "on_behalf_of": subject,
            "db_application_name": application_name,
            "authorization": tool_reason,
            "payroll_opened": False,
            "user": subject,
            "role": role,
            "rule_id": rule["id"],
            "rule_version": rule["version"],
            "cite": decisions[0]["cite"] if decisions else str(rule.get("cite") or "").strip(),
            "headline": fill_template(rule.get("when_missing") or ""),
            "payable": "not evaluated",
            "reasons": [],
            "facts": [],
            "hops": hops,
        }
        if len(decisions) == 1:
            one = decisions[0]
            body["payable"] = one["payable"]
            body["reasons"] = one["reasons"]
            body["headline"] = one["headline"]
            body["facts"] = one["facts"]
            for field in connector.fields:
                body[field] = one.get(field)
        elif decisions:
            body["payable"] = "several"
            body["headline"] = " ".join(item["headline"] for item in decisions)
        encoded = json.dumps(body)
        if any(secret and secret in encoded for secret in (username, lease_id)):
            self._tool_error(msg_id, "response included a secret", status=500)
            return
        record = {
            "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": rule["tool"],
            "decision": "allow", "payable": body["payable"] if len(decisions) == 1 else body["payable"],
            "authorization": tool_reason, "vault_login": True, "vault_role": vault_role,
            "row_count": len(decisions), "rule_id": rule["id"], "rule_version": rule["version"],
            "clause": body["cite"], "ledger": ledger, "statement": statement,
            "reasons": body["reasons"], "hops": hops,
            "rows": [
                {"id": item.get(connector.argument), "payable": item["payable"], "reasons": item["reasons"]}
                for item in decisions
            ],
        }
        if len(decisions) == 1:
            for field in connector.fields:
                record[field] = decisions[0].get(field)
        audit(record)
        flags = ",".join("true" if item["payable"] else "false" for item in decisions) or "none"
        print(
            f"{rule['tool']} rows={len(decisions)} payable={flags} rule={rule['id']}@{rule['version']} "
            f"role={role} vault={vault_role} revoked",
            flush=True,
        )
        self._tool_ok(msg_id, body)

    def _record(self, msg_id, subject: str, actor: str, role: str, arguments: dict) -> None:
        tool_ok, tool_reason, hops = decide(subject, actor, role, "asker", "executor", "allowed_group", "tool:record_invoice")
        if not tool_ok:
            self._block(subject, actor, role, tool_reason, "record_invoice", hops)
            self._deny(msg_id, tool_reason, hops)
            return
        vendor = str(arguments.get("vendor") or "").strip()
        amount = as_amount(arguments.get("amount"))
        po_id, po_err = as_optional_id(arguments.get("po_id"), "po_id") if "po_id" in arguments else (None, None)
        invoice_id, id_err = as_optional_id(arguments.get("invoice_id"), "invoice_id") if "invoice_id" in arguments else (None, None)
        if not vendor or len(vendor) > 80 or amount is None or po_err or id_err:
            reason = po_err or id_err or "vendor and a positive amount are required"
            self._block(subject, actor, role, reason, "record_invoice", hops)
            self._tool_error(msg_id, reason)
            return
        username = ""
        lease_id = ""
        token = ""
        try:
            _spiffe, svid = fetch_svid(VAULT_AUDIENCE)
            unverified = jwt.decode(svid, options={"verify_signature": False})
            if unverified.get("sub") != GATEWAY_ID:
                raise RuntimeError(f"gateway SVID is {unverified.get('sub')}")
            hops.append(hop(
                "spire", subject, role, "jwt-svid", GATEWAY_ID, "allow",
                f"Gateway workload JWT for audience {VAULT_AUDIENCE}", GATEWAY_ID,
            ))
            token = vault_login(svid)
            username, password, lease_id = vault_creds(token, RECORD_ROLE)
            outcome = write_invoice(username, password, subject, vendor, amount, po_id, invoice_id)
            vault_revoke(token, lease_id)
            hops.append(hop(
                "vault", subject, RECORD_ROLE, "INSERT", "invoices", "allow",
                "Credential revoked before the result returned.", GATEWAY_ID,
            ))
        except Exception as exc:  # noqa: BLE001
            if token and lease_id:
                try:
                    vault_revoke(token, lease_id)
                except Exception:
                    pass
            if username:
                ROLE_PATH.write_text(username + "\n")
            hops.append(hop("vault", subject, RECORD_ROLE, "INSERT", "invoices", "error", str(exc), GATEWAY_ID))
            audit({
                "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": "record_invoice",
                "decision": "error", "reason": str(exc), "vault_login": bool(token), "vault_role": RECORD_ROLE,
                "lease_id": lease_id, "hops": hops,
            })
            print(f"error: {exc}", flush=True)
            self._tool_error(msg_id, str(exc), status=500)
            return
        ROLE_PATH.write_text(username + "\n")
        recorded = bool(outcome.get("recorded"))
        reason = str(outcome.get("reason") or "")
        ledger = "Row written. Credential revoked before the result returned."
        if not recorded:
            ledger = f"{reason}. Credential revoked before the result returned."
        body = {
            "recorded": recorded,
            "invoice_id": outcome.get("invoice_id"),
            "vendor": outcome.get("vendor") or vendor,
            "amount": outcome.get("amount") or str(amount),
            "po_id": outcome.get("po_id", po_id),
            "on_behalf_of": subject,
            "db_application_name": outcome.get("application_name"),
            "authorization": tool_reason,
            "reason": reason,
            "payroll_opened": False,
            "user": subject,
            "role": role,
            "hops": hops,
        }
        encoded = json.dumps(body)
        if any(secret and secret in encoded for secret in (username, lease_id, password)):
            self._tool_error(msg_id, "response included a secret", status=500)
            return
        audit({
            "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": "record_invoice",
            "decision": "allow", "recorded": recorded, "payable": "not evaluated",
            "authorization": tool_reason, "vault_login": True, "vault_role": RECORD_ROLE,
            "row_count": 1 if recorded else 0, "ledger": ledger,
            "invoice_id": body.get("invoice_id"), "vendor": body["vendor"],
            "amount": body["amount"], "po_id": body.get("po_id"), "reason": reason, "hops": hops,
        })
        print(f"record_invoice {body.get('invoice_id')} recorded={recorded} role revoked", flush=True)
        self._tool_ok(msg_id, body)

    def _decisions(self, msg_id, subject: str, actor: str, role: str) -> None:
        allowed, reason, hops = decide(subject, actor, role, "asker", "executor", "allowed_group", "tool:decision-log")
        if not allowed:
            self._block(subject, actor, role, reason, "list_decisions", hops)
            self._deny(msg_id, reason, hops)
            return
        rows = []
        if AUDIT_PATH.exists():
            for line in AUDIT_PATH.read_text().splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                item.pop("lease_id", None)
                rows.append(item)
        self._tool_ok(msg_id, {"decisions": rows, "authorization": reason, "user": subject, "role": role, "hops": hops})

    def _block(self, subject: str | None, actor: str | None, role: str, reason: str, tool: str = "", hops: list | None = None) -> None:
        audit({
            "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": tool,
            "decision": "block", "reason": reason, "authorization": reason, "vault_login": False,
            "hops": hops or [],
        })
        print(f"block: {reason}", flush=True)

    def _deny(self, msg_id, reason: str, hops: list[dict]) -> None:
        self._send(403, {"jsonrpc": "2.0", "id": msg_id, "error": {
            "code": -32003, "message": reason, "data": {"hops": hops},
        }})

    def _tool_ok(self, msg_id, payload: dict) -> None:
        self._send(200, {"jsonrpc": "2.0", "id": msg_id, "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}], "isError": False,
        }})

    def _tool_error(self, msg_id, message: str, status: int = 200) -> None:
        self._send(status, {"jsonrpc": "2.0", "id": msg_id, "result": {
            "content": [{"type": "text", "text": message}], "isError": True,
        }})

    def _body(self) -> tuple[dict | None, str | None]:
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length).decode() or "{}")
        except json.JSONDecodeError:
            return None, "body is not json"
        if not isinstance(payload, dict):
            return None, "body is not a json object"
        return payload, None

    def _send(self, status: int, body: dict) -> None:
        raw = json.dumps(body, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def main() -> None:
    payroll_closed()
    load_keys()
    names = ", ".join(f"{rule['id']}@{rule['version']}" for rule in RULES.values())
    print(f"syndic gateway on :9090  rules={names}  audience={RESOURCE_AUDIENCE}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 9090), Handler).serve_forever()


if __name__ == "__main__":
    main()
