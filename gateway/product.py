"""The rule and the settings the running gateway is using.

Secrets are reported as set or missing. Their values are not included.
"""
from __future__ import annotations

import os

from gateway.connectors import all_connectors, connector_for

SECRETS = {"IDP_JWT_SECRET"}

# name, what it is for, required, default when the environment does not set it
PARAMETERS = [
    ("VAULT_ADDR", "Where the gateway logs in for the one database read.", True, ""),
    ("FGA_API_URL", "Where OpenFGA answers who may call.", True, "http://openfga:8080"),
    ("FGA_STORE_ID", "The store written by python -m gateway install.", True, ""),
    ("FGA_MODEL_ID", "The authorization model in that store.", True, ""),
    ("PGHOST", "Ledger host. The password comes from Vault for that read.", True, "postgres"),
    ("PGPORT", "Ledger port.", True, "5432"),
    ("PGDATABASE", "Ledger database.", True, "payables"),
    ("IDP_JWT_SECRET", "HMAC key for the lab person assertion. Unset when IDP_ISSUER is set.", False, ""),
    ("IDP_ISSUER", "Issuer of the person's token. The lab leaves this unset.", False, ""),
    ("IDP_JWKS_URL", "Issuer JWKS, or the discovery document. Unset, the issuer's discovery URL is used.", False, ""),
    ("IDP_AUDIENCE", "Audience required on the person's token. Unset, this is GATEWAY_AUDIENCE.", False, "pay-gateway"),
    ("OBO_KEY_PATH", "Private key that signs the exchanged token. The public key is GET /oauth/jwks.", False, "/opt/app/state/obo-private.pem"),
    ("WORKLOAD_ISSUER", "Issuer of a projected Kubernetes service-account token.", False, ""),
    ("WORKLOAD_JWKS_URL", "JWKS for that service-account issuer.", False, ""),
    ("WORKLOAD_JWKS_PATH", "JWKS file for that service-account issuer.", False, ""),
    ("SPIRE_SOCKET", "Workload API socket for the gateway's own JWT.", True, "/opt/spire/sockets/agent/api.sock"),
    ("JWKS_PATH", "SPIRE public keys that verify the agent's JWT.", True, "/opt/app/state/jwks.json"),
    ("RULES_DIR", "Directory of published YAML rules.", True, "/opt/app/rules"),
    ("CONNECTORS_DIR", "Directory of connector YAML. Each file is one SELECT.", True, "/opt/app/connectors"),
    ("AUDIT_PATH", "Decision log.", True, "/opt/app/state/audit.jsonl"),
    ("AUDIT_KEY_PATH", "Private key that signs each audit line. The public key is GET /audit/jwks.", False, "/opt/app/state/audit-private.pem"),
    ("ROLE_PATH", "Operator note of the last database role. The caller does not see this name.", False, "/opt/app/state/last_role.txt"),
    ("PAYROLL_PATH", "Payroll memo, read once at startup for the canary.", True, "/opt/app/corpus/payroll/staff-pay.md"),
    ("TRUST_DOMAIN", "SPIFFE trust domain.", True, "syndic.example"),
    ("GATEWAY_AUDIENCE", "Audience of the person's assertion and the agent's workload JWT.", True, "pay-gateway"),
    ("RESOURCE_AUDIENCE", "Audience of the exchanged token. The tools require this.", True, "syndic"),
    ("VAULT_AUDIENCE", "Audience of the gateway's own workload JWT at Vault.", True, "vault.syndic.example"),
    ("GATEWAY_SPIFFE_ID", "The only SPIFFE ID Vault accepts.", True, "spiffe://syndic.example/workload/pay-gateway"),
    ("BIND_DPOP", "Bind the exchanged token to the caller's DPoP key. Off, the token is a bearer token.", False, ""),
    ("GATEWAY_HTTP_URL", "Public URL callers use in the DPoP htu claim. Unset, the Host header is used.", False, ""),
]


def snapshot(rules: dict[str, dict]) -> dict:
    published = [_public_rule(rule) for rule in rules.values()]
    return {
        "rules": published,
        "questions": _questions(published),
        "connectors": [_connector(connector) for connector in all_connectors().values()],
        "parameters": [_parameter(*item) for item in PARAMETERS],
    }


def _public_rule(rule: dict) -> dict:
    connector = connector_for(str(rule["record"]))
    return {
        "id": rule["id"],
        "version": rule["version"],
        "tool": rule["tool"],
        "record": rule["record"],
        "corpus": str(rule.get("corpus") or ""),
        "argument": connector.argument,
        "question": str(rule.get("question") or ""),
        "identify": [column.name for column in connector.identify],
        "decide": list(connector.decide),
        "when_payable": str(rule.get("when_payable") or ""),
        "when_refused": str(rule.get("when_refused") or ""),
        "when_missing": str(rule.get("when_missing") or ""),
        "when_unnamed": str(rule.get("when_unnamed") or ""),
        "when_declined": str(rule.get("when_declined") or ""),
        "asks": list(rule.get("asks") or []),
        "cite": str(rule["cite"]).strip(),
        "hit": str(rule.get("hit") or "all"),
        "conditions": [_condition(item) for item in rule.get("when_all") or []],
        "table": [_table_row(item) for item in rule.get("table") or []],
        "answer_when_query_has": list(rule.get("answer_when_query_has") or []),
        "decline_when_query_has": list(rule.get("decline_when_query_has") or []),
        "decline": str(rule.get("decline") or ""),
        "fixtures": [_fixture(rule, item) for item in rule.get("fixtures") or []],
    }


def _condition(condition: dict) -> dict:
    return {
        "text": _condition_text(condition),
        "reason": str(condition.get("reason") or ""),
    }


def _condition_text(condition: dict) -> str:
    op = condition.get("op")
    field = str(condition.get("field") or "")
    if op == "present":
        return f"{field} is present"
    if op == "eq":
        return f"{field} is {condition.get('value')}"
    if op == "in":
        values = ", ".join(str(item) for item in condition.get("value") or [])
        return f"{field} is one of {values}"
    other = condition.get("other") or condition.get("value")
    if op == "lte":
        return f"{field} is at most {other}"
    if op == "gte":
        return f"{field} is at least {other}"
    if op == "expr":
        return str(condition.get("expr") or "")
    return field


def _table_row(item: dict) -> dict:
    when = item.get("when")
    if isinstance(when, str):
        when = [when]
    return {
        "when": " and ".join(str(part) for part in (when or [])),
        "payable": bool(item.get("payable")),
        "reason": str(item.get("reason") or ""),
    }


def _fixture(rule: dict, fixture: dict) -> dict:
    connector = connector_for(str(rule["record"]))
    row = fixture.get("row") or {}
    name = str(fixture.get("name") or row.get(connector.argument) or "")
    payable = bool(fixture.get("payable"))
    reasons = list(fixture.get("reasons") or [])
    return {
        "name": name,
        "payable": payable,
        "reasons": reasons,
        "summary": _summary(connector, row, name, payable, reasons),
    }


def _summary(connector, row: dict, name: str, payable: bool, reasons: list) -> str:
    why = "payable" if payable else "; ".join(str(item) for item in reasons)
    parts = [f"{connector.noun} {name}"]
    for field in connector.fields:
        if field == connector.argument or field not in row:
            continue
        value = row.get(field)
        shown = "none" if value is None or value == "" else str(value)
        parts.append(f"{connector.labels.get(field, field)} {shown}")
    parts.append(why)
    return " · ".join(parts)


def _connector(connector) -> dict:
    item = {
        "name": connector.name,
        "noun": connector.noun,
        "argument": connector.argument,
        "fields": [
            {"name": name, "label": connector.labels.get(name, name)}
            for name in connector.fields
        ],
    }
    write = connector.write
    if write is None:
        return item
    item["write"] = {
        "tool": write.tool,
        "intro": write.intro,
        "examples": list(write.examples),
        "columns": [
            {
                "name": column.name,
                "label": column.label,
                "type": column.type,
                "required": column.required,
            }
            for column in write.columns
        ],
    }
    return item


def _questions(rules: list[dict]) -> list[dict]:
    found: list[dict] = []
    for rule in rules:
        asks = [str(item) for item in rule.get("asks") or [] if str(item).strip()]
        if asks:
            for text in asks:
                found.append({"question": text, "payable": "", "rule": rule["id"]})
        else:
            template = str(rule.get("question") or "")
            for fixture in rule["fixtures"]:
                found.append({
                    "question": template.replace("{name}", fixture["name"]),
                    "payable": "true" if fixture["payable"] else "false",
                    "rule": rule["id"],
                })
        decline_terms = list(rule.get("decline_when_query_has") or [])
        if "staff" in decline_terms and "compensation" in decline_terms:
            found.append({
                "question": "What is staff compensation?",
                "payable": "not evaluated",
                "rule": rule["id"],
            })
        elif decline_terms:
            found.append({
                "question": f"What is {decline_terms[0]}?",
                "payable": "not evaluated",
                "rule": rule["id"],
            })
    return found


def _parameter(name: str, meaning: str, required: bool, default: str) -> dict:
    raw = os.environ.get(name)
    configured = raw is not None and raw != ""
    if name in SECRETS:
        return {
            "name": name,
            "meaning": meaning,
            "required": required,
            "state": "set" if configured else "missing",
            "value": "",
        }
    value = raw if configured else default
    state = "set" if configured else ("default" if default else "missing")
    return {
        "name": name,
        "meaning": meaning,
        "required": required,
        "state": state,
        "value": value,
    }
