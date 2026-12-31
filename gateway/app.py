#!/usr/bin/env python3
"""Syndic gateway.

POST /oauth/token exchanges a person's assertion and the caller JWT-SVID.
OpenFGA must allow that person, through that workload, to enter.
POST /mcp is the tool door. A match tool reads the ledger through the Vault
role on its connector, evaluates the published rule, and revokes the role
before returning. A connector write inserts one row through the Vault role
on that write after the person approves the fields, and revokes the role
before returning. It does not set payable.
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

from gateway.connectors import (
    ConnectorError, PredicateError, all_connectors, compile_query, connector_for, connector_for_tool,
    reload_connectors, where_schema,
)
from gateway.approval import deny_approval, open_approval, take_approval
from gateway.record import coerce, json_values, role_for, tool_schema, write_row
from gateway.replay import consume_write, write_seen
from gateway.failclosed import VAULT_DOWN, block_record, refusal_reason
from gateway.fga import decide
from gateway.product import snapshot
from gateway.rules import evaluate, fill_template, load_rules, passages_for, read_rules, RuleLoadError
from gateway.spiffe import fetch_svid, verify_caller
from gateway.auditlog import append_signed, load_audit_key, public_audit_jwk
from gateway.dpop import jwk_thumbprint, verify_dpop_proof
from gateway.stepup import bind_step_up, verify_step_up
from gateway.tokens import (
    TOKEN_EXCHANGE,
    JwksCache,
    actor_chain,
    actor_matches,
    authorize_exchange,
    ensure_signing_key,
    issue_obo,
    keys_from_document,
    read_prior_obo,
    read_subject_token,
    verify_obo,
)

VAULT_ADDR = os.environ["VAULT_ADDR"].rstrip("/")
PGHOST = os.environ.get("PGHOST", "postgres")
PGPORT = int(os.environ.get("PGPORT", "5432"))
PGDATABASE = os.environ.get("PGDATABASE", "payables")
IDP_SECRET = os.environ.get("IDP_JWT_SECRET", "")
IDP_ISSUER = os.environ.get("IDP_ISSUER", "").strip().rstrip("/")
IDP_JWKS_URL = os.environ.get("IDP_JWKS_URL", "").strip()
IDP_AUDIENCE = os.environ.get("IDP_AUDIENCE", "").strip() or os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
OBO_KEY_PATH = Path(os.environ.get("OBO_KEY_PATH", "/opt/app/state/obo-private.pem"))
SA_ISSUER = os.environ.get("WORKLOAD_ISSUER", "").strip().rstrip("/")
SA_JWKS_URL = os.environ.get("WORKLOAD_JWKS_URL", "").strip()
SA_JWKS_PATH = os.environ.get("WORKLOAD_JWKS_PATH", "").strip()
AUDIT_PATH = Path(os.environ.get("AUDIT_PATH", "/opt/app/state/audit.jsonl"))
AUDIT_KEY_PATH = Path(os.environ.get("AUDIT_KEY_PATH", "/opt/app/state/audit-private.pem"))
ROLE_PATH = Path(os.environ.get("ROLE_PATH", "/opt/app/state/last_role.txt"))
JWKS_PATH = Path(os.environ.get("JWKS_PATH", "/opt/app/state/jwks.json"))
PAYROLL_PATH = Path(os.environ.get("PAYROLL_PATH", "/opt/app/corpus/payroll/staff-pay.md"))
TRUST_DOMAIN = os.environ.get("TRUST_DOMAIN", "syndic.example")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RESOURCE_AUDIENCE = os.environ.get("RESOURCE_AUDIENCE", "syndic")
VAULT_AUDIENCE = os.environ.get("VAULT_AUDIENCE", "vault.syndic.example")
GATEWAY_ID = os.environ.get("GATEWAY_SPIFFE_ID", f"spiffe://{TRUST_DOMAIN}/workload/pay-gateway")
CANARY = "compensation figures"
GATEWAY_HTTP_URL = os.environ.get("GATEWAY_HTTP_URL", "").strip().rstrip("/")


def bind_dpop() -> bool:
    return os.environ.get("BIND_DPOP", "").strip().lower() in {"1", "true", "yes", "required"}


RULES = load_rules()
_keys: dict[str, jwt.PyJWK] = {}
_idp_keys: JwksCache | None = None
_sa_keys = None
_obo_private = None
_obo_public = None
_obo_jwk: dict = {}


def load_keys() -> None:
    global _idp_keys, _sa_keys, _obo_private, _obo_public, _obo_jwk
    doc = json.loads(JWKS_PATH.read_text())
    _keys.clear()
    for entry in doc.get("keys", []):
        if entry.get("use") == "jwt-svid":
            _keys[entry["kid"]] = jwt.PyJWK(entry)
    if IDP_ISSUER:
        _idp_keys = JwksCache(IDP_JWKS_URL or f"{IDP_ISSUER}/.well-known/openid-configuration")
    if SA_JWKS_PATH:
        _sa_keys = keys_from_document(json.loads(Path(SA_JWKS_PATH).read_text()))
    elif SA_JWKS_URL:
        _sa_keys = JwksCache(SA_JWKS_URL)
    _obo_private, _obo_jwk = ensure_signing_key(OBO_KEY_PATH)
    _obo_public = _obo_private.public_key()
    load_audit_key(AUDIT_KEY_PATH)


def verify_actor(token: str) -> tuple[str | None, str | None]:
    return verify_caller(
        token, _keys, GATEWAY_AUDIENCE, TRUST_DOMAIN, sa_issuer=SA_ISSUER, sa_keys=_sa_keys,
    )


def nest_preview(actor: str, prior_act: dict | None) -> dict:
    node: dict = {"sub": actor}
    if prior_act:
        node["act"] = prior_act
    return node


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
    """Append one signed JSON line to AUDIT_PATH.

    The line holds a hash of the line before it. GET /audit/jwks is the
    public key. docs/CONTRACTS.md is the full contract.
    """
    record["ts"] = time.time()
    append_signed(AUDIT_PATH, record)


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
        names = ", ".join(f"{column.name} ({column.type})" for column in connector.identify)
        tools.append({
            "name": rule["tool"],
            "description": (
                f"Evaluate rule {rule['id']} version {rule['version']} for each {connector.name} the filter names. "
                f"where may use {names}. One flag per row. Values come from the ledger."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "where": where_schema(connector),
                    connector.argument: {"type": "integer"},
                },
            },
        })
    for connector in all_connectors().values():
        write = connector.write
        if write is None:
            continue
        tools.append({
            "name": write.tool,
            "description": write.description,
            "inputSchema": tool_schema(write),
        })
    return tools


def _vault_error(exc: BaseException, detail: str) -> RuntimeError:
    if refusal_reason(exc) == VAULT_DOWN:
        return RuntimeError(VAULT_DOWN)
    return RuntimeError(detail)


def vault_login(svid: str) -> str:
    role = os.environ.get("VAULT_LOGIN_ROLE", "pay-gateway")
    body = json.dumps({"role": role, "jwt": svid}).encode()
    req = request.Request(f"{VAULT_ADDR}/v1/auth/jwt/login", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=5) as resp:
            doc = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        raise _vault_error(exc, f"vault login failed: {exc.read().decode(errors='replace')}") from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(VAULT_DOWN) from exc
    return doc["auth"]["client_token"]


def vault_creds(token: str, role: str = "ap-invoice-match") -> tuple[str, str, str]:
    req = request.Request(f"{VAULT_ADDR}/v1/database/creds/{role}", headers={"X-Vault-Token": token})
    try:
        with request.urlopen(req, timeout=8) as resp:
            doc = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        raise _vault_error(exc, f"vault creds failed: {exc.read().decode(errors='replace')}") from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(VAULT_DOWN) from exc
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
        raise _vault_error(exc, f"revoke failed: {exc.read().decode(errors='replace')}") from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(VAULT_DOWN) from exc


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

    def _http_url(self, path: str) -> str:
        if GATEWAY_HTTP_URL:
            return f"{GATEWAY_HTTP_URL}{path}"
        host = self.headers.get("Host") or "127.0.0.1:9090"
        return f"http://{host}{path}"

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send(200, {"status": "ok", "rules": sorted(rule["id"] for rule in RULES.values())})
            return
        if self.path == "/oauth/jwks":
            self._send(200, {"keys": [_obo_jwk]})
            return
        if self.path == "/audit/jwks":
            self._send(200, {"keys": [public_audit_jwk()]})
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
        if self.path == "/connectors/reload":
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                self.rfile.read(length)
            err = reload_connectors()
            if err:
                self._send(400, {"error": err})
                return
            self._send(200, {"status": "ok", "connectors": sorted(all_connectors())})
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
        claims, subject_err = read_subject_token(
            subject_token, IDP_SECRET, _obo_public, IDP_AUDIENCE, issuer=IDP_ISSUER, jwks=_idp_keys,
        )
        prior_act = None
        if subject_err == "token has already been exchanged":
            claims, subject_err = read_prior_obo(subject_token, _obo_public, RESOURCE_AUDIENCE)
            if claims is not None:
                prior_act = claims.get("act") if isinstance(claims.get("act"), dict) else None
        if subject_err or claims is None:
            reason = subject_err or "invalid subject token"
            # The person is not known, because their token did not verify. The
            # program may be: if its workload token verifies, the log says which
            # program tried. An unverified claim is never written as a subject.
            caller, caller_err = verify_actor(actor_token)
            caller = "" if caller_err or not caller else caller
            denied = hop("token", "", "", "assertion", "oauth/token", "deny", reason, caller)
            self._refuse_exchange("", caller, "", reason, [denied])
            return
        subject = str(claims.get("sub") or "")
        role = role_of(claims)
        actor, work_err = verify_actor(actor_token)
        if work_err or not actor:
            reason = work_err or "invalid actor token"
            denied = hop("spire", subject, role, "jwt-svid", GATEWAY_AUDIENCE, "deny", reason)
            self._refuse_exchange(subject, "", role, reason, [denied])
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
        if prior_act:
            for prior in actor_chain(claims):
                prior_ok, prior_reason, prior_hops = decide(
                    subject, prior, role, "asker", "executor", "allowed_group", "tool:console",
                )
                hops.extend(prior_hops)
                if not prior_ok:
                    self._refuse_exchange(subject, actor, role, prior_reason, hops)
                    return
            hops.append(hop(
                "token", subject, role, "delegate", requested, "allow",
                f"Prior actor {prior_act.get('sub')}. Current actor {actor}", actor,
            ))
        allowed, fga_reason, fga_hops = decide(subject, actor, role, "asker", "executor", "allowed_group", "tool:console")
        hops.extend(fga_hops)
        if not allowed:
            self._refuse_exchange(subject, actor, role, fga_reason, hops)
            return
        groups = [str(item) for item in claims.get("groups") or []]
        dpop_proof = self.headers.get("DPoP", "")
        dpop_jkt = None
        if dpop_proof.strip() or bind_dpop():
            if not dpop_proof.strip():
                hops.append(hop("dpop", subject, role, "dpop", requested, "deny", "DPoP proof is required", actor))
                self._refuse_exchange(subject, actor, role, "DPoP proof is required", hops)
                return
            jwk, dpop_err = verify_dpop_proof(dpop_proof, "POST", self._http_url("/oauth/token"))
            if dpop_err or jwk is None:
                reason = dpop_err or "DPoP proof is invalid"
                hops.append(hop("dpop", subject, role, "dpop", requested, "deny", reason, actor))
                self._refuse_exchange(subject, actor, role, reason, hops)
                return
            dpop_jkt = jwk_thumbprint(jwk)
            hops.append(hop(
                "dpop", subject, role, "dpop", requested, "allow",
                f"DPoP public key thumbprint {dpop_jkt[:16]}… bound on issue.", actor,
            ))
        token = issue_obo(
            subject, actor, groups, RESOURCE_AUDIENCE, _obo_private,
            prior_act=prior_act, dpop_jkt=dpop_jkt,
        )
        hops.append(hop(
            "token", subject, role, "issue", RESOURCE_AUDIENCE, "allow",
            f"Two-minute on-behalf-of token. Subject {subject}. Actor {actor}. Audience {RESOURCE_AUDIENCE}.",
            actor,
        ))
        chain = " -> ".join(reversed(actor_chain({"act": nest_preview(actor, prior_act)})))
        print(f"exchanged sub={subject} role={role} act={actor} chain={chain} aud={RESOURCE_AUDIENCE}", flush=True)
        token_type = "DPoP" if dpop_jkt else "Bearer"
        self._send(200, {
            "access_token": token,
            "issued_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "token_type": token_type,
            "expires_in": 120,
            "hops": hops,
        })

    def _refuse_exchange(self, subject: str, actor: str, role: str, reason: str, hops: list[dict]) -> None:
        record = block_record(subject, role, actor, GATEWAY_ID, "console", reason, hops)
        record["payable"] = "not reached"
        record["ledger"] = "Not contacted. The model was not called."
        audit(record)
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
        recording = connector_for_tool(name)
        if recording is not None:
            self._record(msg_id, subject, actor, role, recording, arguments, str(obo.get("jti") or ""))
            return
        if name in RULES:
            self._match(msg_id, subject, actor, role, RULES[name], arguments)
            return
        self._block(subject, actor, role, f"unknown tool: {name}", name)
        self._tool_error(msg_id, f"unknown tool: {name}")

    def _tool_auth(self) -> tuple[dict | None, str | None, str | None]:
        header = self.headers.get("Authorization", "")
        dpop_proof = self.headers.get("DPoP", "")
        workload = self.headers.get("X-Workload-SVID", "")
        if not workload:
            return None, None, "on-behalf-of token and workload SVID are both required"
        if header.startswith("DPoP "):
            raw_token = header.removeprefix("DPoP ").strip()
        elif header.startswith("Bearer "):
            raw_token = header.removeprefix("Bearer ").strip()
        else:
            return None, None, "on-behalf-of token and workload SVID are both required"
        obo, obo_err = verify_obo(raw_token, _obo_public, RESOURCE_AUDIENCE)
        if obo_err or obo is None:
            return None, None, obo_err or "not an on-behalf-of token"
        cnf = obo.get("cnf") if isinstance(obo.get("cnf"), dict) else {}
        jkt = str(cnf.get("jkt") or "")
        if jkt or bind_dpop():
            if not jkt:
                return obo, None, "the exchanged token is not DPoP-bound"
            if jkt and header.startswith("Bearer "):
                return obo, None, "use Authorization: DPoP for a DPoP-bound token"
            if not dpop_proof.strip():
                return obo, None, "DPoP proof is required"
            proof_jwk, dpop_err = verify_dpop_proof(dpop_proof, "POST", self._http_url("/mcp"), raw_token)
            if dpop_err or proof_jwk is None:
                return obo, None, dpop_err or "DPoP proof is invalid"
            if jwk_thumbprint(proof_jwk) != jkt:
                return obo, None, "DPoP proof key does not match the token"
        elif header.startswith("DPoP "):
            return obo, None, "the exchanged token is not DPoP-bound"
        actor, work_err = verify_actor(workload.strip())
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
        password = ""
        lease_id = ""
        token = ""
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
                f"Vault minted {vault_role}. Session stamped {application_name}. Credential revoked before the result returned.",
                GATEWAY_ID,
            ))
        except Exception as exc:  # noqa: BLE001
            self._vault_failed(
                msg_id, subject, actor, role, vault_role, rule["tool"], hops, exc,
                username, lease_id, token, "SELECT", "ledger",
            )
            return
        if application_name != subject:
            self._tool_error(msg_id, "database session was not stamped with the person", status=500)
            return
        hops.append(hop(
            "ledger", subject, role, "SELECT", connector.name, "allow",
            f"Read {len(rows)} row(s) with the connector SELECT. The caller sent a filter, not SQL.",
            GATEWAY_ID,
        ))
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
        if any(secret and secret in encoded for secret in (username, lease_id, password)):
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

    def _record(self, msg_id, subject: str, actor: str, role: str, connector, arguments: dict, jti: str) -> None:
        write = connector.write
        vault_role = role_for(write)
        tool_ok, tool_reason, hops = decide(subject, actor, role, "asker", "executor", "allowed_group", f"tool:{write.tool}")
        if not tool_ok:
            self._block(subject, actor, role, tool_reason, write.tool, hops)
            self._deny(msg_id, tool_reason, hops)
            return
        values, problem = coerce(write, arguments)
        if problem:
            self._block(subject, actor, role, problem, write.tool, hops)
            self._tool_error(msg_id, problem, hops=hops)
            return
        approval_id = str(arguments.get("approval_id") or "")
        if arguments.get("deny"):
            denied = deny_approval(approval_id, subject, actor)
            reason = denied or "The person denied this write. Nothing was written."
            hops.append(hop(
                "approval", subject, role, "denied", write.tool, "deny",
                reason, actor,
            ))
            self._block(subject, actor, role, reason, write.tool, hops)
            self._tool_error(msg_id, reason, hops=hops)
            return
        if not approval_id:
            pending = open_approval(subject, actor, write.tool, values, jti)
            hops.append(hop(
                "approval", subject, role, "pending", write.tool, "allow",
                "The write is waiting for the person to approve these fields.", actor,
            ))
            body = {
                "recorded": False,
                "pending": True,
                "approval_id": pending["approval_id"],
                "expires_in": pending["expires_in"],
                "digest": pending["digest"],
                "on_behalf_of": subject,
                "authorization": tool_reason,
                "reason": "Waiting for the person to approve these fields.",
                "payroll_opened": False,
                "user": subject,
                "role": role,
                "noun": connector.noun,
                "tool": write.tool,
                "hops": hops,
            }
            body.update(json_values(values))
            audit({
                "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": write.tool,
                "decision": "pending", "recorded": False, "payable": "not evaluated",
                "authorization": tool_reason, "vault_login": False, "row_count": 0,
                "ledger": "Not contacted. The write is waiting for approval.",
                "reason": body["reason"], "approval_id": pending["approval_id"], "hops": hops,
            })
            print(f"{write.tool} pending approval {pending['approval_id']}", flush=True)
            self._tool_ok(msg_id, body)
            return
        if bind_step_up():
            step_token = str(arguments.get("step_up_token") or "").strip()
            step_err = verify_step_up(step_token, subject, approval_id)
            if step_err:
                hops.append(hop(
                    "step-up", subject, role, "step-up", write.tool, "deny", step_err, actor,
                ))
                self._block(subject, actor, role, step_err, write.tool, hops)
                self._tool_error(msg_id, step_err, hops=hops)
                return
            hops.append(hop(
                "step-up", subject, role, "step-up", write.tool, "allow",
                "Step-up token bound to this person and approval id.", actor,
            ))
        approval_err = take_approval(approval_id, subject, actor, write.tool, values, jti)
        if approval_err:
            reused = write_seen(jti)
            if reused:
                approval_err = "this write token was already used"
            hops.append(hop(
                "approval", subject, role, "replay" if reused else "approved",
                write.tool, "deny", approval_err, actor,
            ))
            self._block(subject, actor, role, approval_err, write.tool, hops)
            self._tool_error(msg_id, approval_err, hops=hops)
            return
        replay_err = consume_write(jti)
        if replay_err:
            hops.append(hop(
                "approval", subject, role, "replay", write.tool, "deny",
                replay_err, actor,
            ))
            self._block(subject, actor, role, replay_err, write.tool, hops)
            self._tool_error(msg_id, replay_err, hops=hops)
            return
        hops.append(hop(
            "approval", subject, role, "approved", write.tool, "allow",
            "The person approved these fields. The write token is single use.", actor,
        ))
        username = ""
        password = ""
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
            username, password, lease_id = vault_creds(token, vault_role)
            outcome = write_row(write, username, password, subject, values)
            vault_revoke(token, lease_id)
            hops.append(hop(
                "vault", subject, vault_role, "INSERT", write.table, "allow",
                "Credential revoked before the result returned.", GATEWAY_ID,
            ))
        except Exception as exc:  # noqa: BLE001
            self._vault_failed(
                msg_id, subject, actor, role, vault_role, write.tool, hops, exc,
                username, lease_id, token, "INSERT", write.table,
            )
            return
        ROLE_PATH.write_text(username + "\n")
        recorded = bool(outcome.get("recorded"))
        reason = str(outcome.get("reason") or "")
        stored = outcome.get("values") if isinstance(outcome.get("values"), dict) else {}
        ledger = "Row written. Credential revoked before the result returned."
        if not recorded:
            ledger = f"{reason}. Credential revoked before the result returned."
        hops.append(hop(
            "ledger", subject, role, "INSERT", write.table,
            "allow" if recorded else "deny", ledger, GATEWAY_ID,
        ))
        body = {
            "recorded": recorded,
            "on_behalf_of": subject,
            "db_application_name": outcome.get("application_name"),
            "authorization": tool_reason,
            "reason": reason,
            "payroll_opened": False,
            "user": subject,
            "role": role,
            "noun": connector.noun,
            "tool": write.tool,
            "approval_id": approval_id,
            "hops": hops,
        }
        body.update(stored)
        encoded = json.dumps(body, default=str)
        if any(secret and secret in encoded for secret in (username, lease_id, password)):
            self._tool_error(msg_id, "response included a secret", status=500)
            return
        audit_row = {
            "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": write.tool,
            "decision": "allow", "recorded": recorded, "payable": "not evaluated",
            "authorization": tool_reason, "vault_login": True, "vault_role": vault_role,
            "row_count": 1 if recorded else 0, "ledger": ledger, "reason": reason, "hops": hops,
        }
        audit_row.update(stored)
        audit(audit_row)
        print(f"{write.tool} {stored.get(connector.argument)} recorded={recorded} role revoked", flush=True)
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

    def _vault_failed(
        self, msg_id, subject: str, actor: str, role: str, vault_role: str, tool: str, hops: list,
        exc: BaseException, username: str, lease_id: str, token: str, permission: str, obj: str,
    ) -> None:
        if token and lease_id:
            try:
                vault_revoke(token, lease_id)
            except Exception as revoke_exc:
                hops.append(hop(
                    "vault", subject, vault_role, permission, obj, "deny",
                    f"revoke failed: {revoke_exc}", GATEWAY_ID,
                ))
        if username:
            ROLE_PATH.write_text(username + "\n")
        down = refusal_reason(exc)
        if down:
            hops.append(hop("vault", subject, vault_role, permission, obj, "deny", down, GATEWAY_ID))
            audit(block_record(subject, role, actor, GATEWAY_ID, tool, down, hops))
            print(f"block: {down}", flush=True)
            self._tool_error(msg_id, down, status=503)
            return
        hops.append(hop("vault", subject, vault_role, permission, obj, "error", str(exc), GATEWAY_ID))
        audit({
            "subject": subject, "role": role, "actor": actor, "gateway": GATEWAY_ID, "tool": tool,
            "decision": "error", "reason": str(exc), "vault_login": bool(token), "vault_role": vault_role,
            "lease_id": lease_id, "hops": hops,
        })
        print(f"error: {exc}", flush=True)
        self._tool_error(msg_id, str(exc), status=500)

    def _block(self, subject: str | None, actor: str | None, role: str, reason: str, tool: str = "", hops: list | None = None) -> None:
        audit(block_record(subject or "", role, actor or "", GATEWAY_ID, tool, reason, hops or []))
        print(f"block: {reason}", flush=True)

    def _deny(self, msg_id, reason: str, hops: list[dict]) -> None:
        self._send(403, {"jsonrpc": "2.0", "id": msg_id, "error": {
            "code": -32003, "message": reason, "data": {"hops": hops},
        }})

    def _tool_ok(self, msg_id, payload: dict) -> None:
        self._send(200, {"jsonrpc": "2.0", "id": msg_id, "result": {
            "content": [{"type": "text", "text": json.dumps(payload, default=str)}], "isError": False,
        }})

    def _tool_error(self, msg_id, message: str, status: int = 200, hops: list | None = None) -> None:
        result: dict = {
            "content": [{"type": "text", "text": message}], "isError": True,
        }
        if hops:
            result["hops"] = hops
        self._send(status, {"jsonrpc": "2.0", "id": msg_id, "result": result})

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
    if not IDP_SECRET and not IDP_ISSUER:
        raise SystemExit("set IDP_JWT_SECRET or IDP_ISSUER")
    payroll_closed()
    load_keys()
    names = ", ".join(f"{rule['id']}@{rule['version']}" for rule in RULES.values())
    print(f"syndic gateway on :9090  rules={names}  audience={RESOURCE_AUDIENCE}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 9090), Handler).serve_forever()


if __name__ == "__main__":
    main()
