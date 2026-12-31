#!/usr/bin/env python3
"""Syndic lab screen and the AP agent.

The browser talks only to this process. Ask, Record, and Decisions are tabs
on this port. This process is the AP agent workload. It exchanges the person's
assertion, calls MCP, then asks the model to write the explanation or to fill
in an invoice. The model does not receive the token or the workload JWT.
"""
from __future__ import annotations

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request

from gateway.ask_login import (
    configured as login_configured,
    cookie_header,
    finish_login,
    login_redirect,
    logout,
    session_from_cookie,
)
from gateway.authz_data import load_users
from gateway.connectors import ConnectorError, reload_connectors
from gateway.dpop_client import exchange_headers, mcp_headers
from gateway.rules import load_rules, swap_rules
from gateway.spiffe import fetch_svid
from gateway.tokens import TOKEN_EXCHANGE, mint_user_assertion

GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
PLANNER = os.environ.get("PLANNER_URL", "http://planner:8786").rstrip("/")
PUBLISH = os.environ.get("PUBLISH_URL", "http://publish:8789").rstrip("/")
OLLAMA = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen2.5:7b")
IDP_SECRET = os.environ.get("IDP_JWT_SECRET", "")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RESOURCE_AUDIENCE = os.environ.get("RESOURCE_AUDIENCE", "syndic")
WEB_ROOT = Path(os.environ.get("WEB_ROOT", "/opt/app/web"))
DECISIONS = Path(os.environ.get("DECISIONS_PATH", "/opt/app/state/decisions.jsonl"))


def directory() -> tuple[dict[str, list[str]], list[str]]:
    people: dict[str, list[str]] = {}
    roles: list[str] = []
    for user_id, group in load_users():
        people.setdefault(user_id, [])
        if group not in people[user_id]:
            people[user_id].append(group)
        if group not in roles:
            roles.append(group)
    return people, roles


def reload_people() -> str | None:
    try:
        people, roles = directory()
    except (FileNotFoundError, ValueError) as exc:
        return str(exc)
    PEOPLE.clear()
    PEOPLE.update(people)
    ROLES.clear()
    ROLES.update(roles)
    ROLE_ORDER[:] = roles
    return None


PEOPLE, ROLE_ORDER = directory()
ROLES = set(ROLE_ORDER)
AUDITOR = ("auditor", ["access"])
RULES = load_rules()
PREDICATE_SYSTEM = (
    "You name ledger rows. Return only a JSON object with a where list. "
    "Each item has column, op, and value. Each column in the request lists the ops it takes. Use only those. "
    "Use eq for a number column. Use contains for a text column, with one word or a short phrase taken from the question. "
    "Use only the columns in the request. "
    "Do not invent a text filter from words that only say a value is missing. "
    "If the question names none of the columns, return {\"where\":[]}."
)
SYSTEM = (
    "You are an accounts payable clerk. Write one sentence per headline, in order. "
    "Start each sentence with the headline you were given. "
    "Use only the fields and the payable flag from that row. "
    "Do not state a compensation figure. Do not say that a payment was sent."
)


def post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 30) -> tuple[int, dict]:
    raw = json.dumps(payload).encode()
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    req = request.Request(url, data=raw, headers=merged)
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body or "{}")
        except json.JSONDecodeError:
            return exc.code, {"error_description": body[:400]}


def mcp(method: str, token: str, svid: str, params: dict | None = None, msg_id: int = 1) -> tuple[int, dict]:
    body: dict = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        body["params"] = params
    return post_json(f"{GATEWAY}/mcp", body, mcp_headers(token, svid))


def tool_payload(doc: dict) -> tuple[dict | None, str | None, list]:
    if "error" in doc:
        err = doc.get("error") or {}
        data = err.get("data") if isinstance(err.get("data"), dict) else {}
        hops = data.get("hops") if isinstance(data.get("hops"), list) else []
        return None, str(err.get("message") or "tool failed"), hops
    result = doc.get("result") or {}
    if result.get("isError"):
        content = result.get("content") or [{}]
        hops = result.get("hops") if isinstance(result.get("hops"), list) else []
        return None, str(content[0].get("text") or "tool failed"), hops
    content = result.get("content") or []
    if content and isinstance(content[0].get("text"), str):
        payload = json.loads(content[0]["text"])
        hops = payload.get("hops") if isinstance(payload, dict) and isinstance(payload.get("hops"), list) else []
        return payload, None, hops
    return None, "tool returned no result", []


def trace(name: str, user: str, role: str, permission: str, obj: str, decision: str, detail: str, actor: str = "") -> dict:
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


def without_hops(payload: dict | None) -> dict | None:
    if not isinstance(payload, dict):
        return payload
    return {key: value for key, value in payload.items() if key != "hops"}


def person_assertion(user: str, groups: list[str], assertion: str | None = None) -> str:
    if assertion is not None:
        return assertion
    if not IDP_SECRET:
        raise RuntimeError("set IDP_JWT_SECRET or sign in")
    return mint_user_assertion(user, groups, GATEWAY_AUDIENCE, IDP_SECRET)


def exchange(
    user: str,
    groups: list[str],
    assertion: str | None = None,
    via_planner: bool = False,
) -> tuple[str | None, str, str | None, list]:
    subject = person_assertion(user, groups, assertion)
    hops: list = []
    if via_planner:
        status, delegated = post_json(f"{PLANNER}/delegate", {"subject_token": subject})
        hops.extend(delegated.get("hops") if isinstance(delegated.get("hops"), list) else [])
        if status != 200 or not delegated.get("access_token"):
            reason = str(delegated.get("error_description") or delegated.get("error") or f"planner http {status}")
            return None, str(delegated.get("actor") or "planner-agent"), reason, hops
        subject = str(delegated.get("access_token") or "")
        hops.append(trace(
            "planner", user, groups[0] if groups else "", "delegate", "planner-agent", "allow",
            "Planner exchanged the person's token. The AP agent will exchange that hop.",
            str(delegated.get("actor") or ""),
        ))
    spiffe_id, svid = fetch_svid(GATEWAY_AUDIENCE)
    hops.append(trace(
        "spire", user, groups[0] if groups else "", "jwt-svid", spiffe_id, "allow",
        f"AP agent fetched a workload JWT for audience {GATEWAY_AUDIENCE}", spiffe_id,
    ))
    status, body = post_json(f"{GATEWAY}/oauth/token", {
        "grant_type": TOKEN_EXCHANGE,
        "subject_token": subject,
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "actor_token": svid,
        "actor_token_type": "urn:ietf:params:oauth:token-type:jwt",
        "audience": RESOURCE_AUDIENCE,
    }, exchange_headers())
    hops.extend(body.get("hops") if isinstance(body.get("hops"), list) else [])
    if status != 200:
        reason = str(body.get("error_description") or body.get("error") or f"exchange http {status}")
        return None, spiffe_id, reason, hops
    return str(body.get("access_token") or ""), spiffe_id, None, hops


def chat(system: str, user: str, timeout: int = 180) -> tuple[str, str]:
    body = json.dumps({
        "model": CHAT_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "stream": False,
        "options": {"temperature": 0},
    }).encode()
    req = request.Request(f"{OLLAMA}/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            doc = json.loads(resp.read().decode())
    except error.URLError as exc:
        return "", f"The model did not answer ({exc}). The payable flag is the gateway's."
    return str((doc.get("message") or {}).get("content") or "").strip(), ""


def json_object(text: str) -> dict | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        value = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def filter_columns(listing: dict, tool: str) -> list[dict] | None:
    """The columns a filter may name, read from what tools/list published.

    The agent has no connector file. The schema of `where` lists, for each
    identifying column, its name, the ops it takes, and the type of its value.
    """
    tools = (listing.get("result") or {}).get("tools")
    if not isinstance(tools, list):
        return None
    for item in tools:
        if not isinstance(item, dict) or item.get("name") != tool:
            continue
        schema = ((item.get("inputSchema") or {}).get("properties") or {}).get("where") or {}
        options = (schema.get("items") or {}).get("oneOf")
        if not isinstance(options, list):
            return None
        columns = []
        for option in options:
            props = option.get("properties") or {}
            name = (props.get("column") or {}).get("const")
            ops = (props.get("op") or {}).get("enum")
            kind = "number" if (props.get("value") or {}).get("type") == "number" else "text"
            if isinstance(name, str) and isinstance(ops, list):
                columns.append({"name": name, "type": kind, "ops": [str(op) for op in ops]})
        return columns or None
    return None


def name_rows(question: str, columns: list[dict], earlier: str = "") -> tuple[list | None, str]:
    user = json.dumps({"question": question, "columns": columns, "error": earlier})
    text, model_error = chat(PREDICATE_SYSTEM, user)
    if model_error:
        return None, model_error
    parsed = json_object(text)
    where = None if parsed is None else parsed.get("where")
    if not isinstance(where, list):
        return None, "The model did not name a row."
    return where, ""


def explain(question: str, payload: dict) -> tuple[str, str]:
    headlines = [str(item) for item in payload.get("headlines") or [] if str(item).strip()]
    correction = ""
    text = ""
    for _attempt in range(2):
        user = question + "\n\nTool results:\n" + json.dumps(payload) + correction
        text, model_error = chat(SYSTEM, user)
        if model_error:
            return "", model_error
        lowered = text.lower()
        missing = [item for item in headlines if item.lower() not in lowered]
        if missing:
            correction = "\n\nStart with these headlines, in order: " + " ".join(headlines)
            continue
        return text, ""
    return text, ""


def remember(record: dict) -> None:
    record["ts"] = time.time()
    DECISIONS.parent.mkdir(parents=True, exist_ok=True)
    with DECISIONS.open("a") as handle:
        handle.write(json.dumps(record) + "\n")


def _shown_name(user: str, display: str = "") -> str:
    text = (display or "").strip()
    return text or user


def present_refusal(user: str, groups: list[str], question: str, agent: str, reason: str, hops: list | None = None, display: str = "") -> dict:
    short = agent.rstrip("/").split("/")[-1]
    shown = _shown_name(user, display)
    return {
        "question": question,
        "headline": "No tool token",
        "payable": "not reached",
        "person": user,
        "display": shown,
        "group": ", ".join(groups),
        "agent": short,
        "facts": [],
        "clause": "No clause. The corpus was not opened.",
        "explanation": "",
        "model_error": "",
        "authorization": reason,
        "ledger": "Not contacted. The model was not called.",
        "asked": f"Asked by {shown} through the AP agent",
        "hops": hops or [],
    }


def rule_by_id(rule_id: str) -> dict | None:
    for rule in RULES.values():
        if rule["id"] == rule_id:
            return rule
    return None


def present_answer(user: str, groups: list[str], question: str, agent: str, policy: dict, match: dict | None, explanation: str, model_error: str, hops: list | None = None, headline: str = "", ledger: str = "Not read.", display: str = "") -> dict:
    short = agent.rstrip("/").split("/")[-1]
    passages = policy.get("passages") or []
    clause = passages[0]["text"] if passages else str(policy.get("reason") or "No clause returned.")
    rows = match.get("rows") if isinstance(match, dict) else None
    shown = _shown_name(user, display)
    record = {
        "question": question,
        "person": user,
        "display": shown,
        "group": ", ".join(groups),
        "agent": short,
        "clause": clause,
        "explanation": explanation,
        "model_error": model_error,
        "authorization": policy.get("authorization") or "",
        "asked": f"Asked by {shown} through the AP agent",
        "chain": short,
        "hops": hops or [],
        "facts": [],
        "rows": rows or [],
        "headline": headline,
        "payable": "not evaluated",
        "ledger": ledger,
        "statement": str(match.get("statement") or "") if isinstance(match, dict) else "",
    }
    if not isinstance(match, dict):
        return record
    record["authorization"] = f"{match.get('authorization', '')}. {policy.get('authorization', '')}".strip(". ")
    record["clause"] = str(match.get("cite") or clause)
    if match.get("found") is False:
        record["ledger"] = "The ledger has no row. Credential revoked."
        return record
    if match.get("payable") == "several":
        record["payable"] = "several"
        record["headline"] = str(match.get("headline") or headline)
        record["ledger"] = "Rows read. Credential revoked before the result returned."
        return record
    if "payable" in match and match.get("payable") != "not evaluated":
        record["payable"] = "true" if match.get("payable") is True else "false"
        record["headline"] = str(match.get("headline") or headline)
        record["facts"] = match.get("facts") or []
        record["ledger"] = "Row read. Credential revoked before the result returned."
        if match.get("reasons"):
            record["ledger"] = "Row read. " + "; ".join(match["reasons"]) + ". Credential revoked before the result returned."
    return record


def _call_match(
    token: str, svid: str, tool: str, where: list, hops: list, user: str, role: str, spiffe_id: str,
) -> tuple[dict | None, str | None]:
    _status, match_doc = mcp("tools/call", token, svid, {"name": tool, "arguments": {"where": where}}, 3)
    match, match_err, match_hops = tool_payload(match_doc)
    if _status == 200:
        hops.append(trace(
            "token", user, role, "on-behalf-of", "mcp", "allow",
            f"{tool} on the resource door POST /mcp. DPoP token audience {RESOURCE_AUDIENCE}. Workload JWT matched act.",
            spiffe_id,
        ))
    hops.extend(match_hops)
    return match, match_err


def _shown_rows(match: dict | None) -> list[dict]:
    if not isinstance(match, dict):
        return []
    shown = []
    for row in match.get("rows") or []:
        if isinstance(row, dict):
            shown.append({key: value for key, value in row.items() if key != "hops"})
    return shown


def _without_absence(where: list) -> list:
    kept = []
    for item in where:
        if not isinstance(item, dict):
            continue
        value = str(item.get("value") or "").lower()
        if item.get("op") == "contains" and any(word in value for word in ("no ", "not ", "missing", "without", "none")):
            continue
        kept.append(item)
    return kept


def _headlines(fallback: str, rows: list[dict]) -> list[str]:
    found = [str(row.get("headline") or "") for row in rows if str(row.get("headline") or "").strip()]
    if found:
        return found
    return [fallback] if fallback else []


def ask(
    user: str,
    question: str,
    role: str,
    rule_id: str,
    assertion: str | None = None,
    display: str = "",
    via_planner: bool = False,
) -> dict:
    groups = [role]
    hops = [trace("request", user, role, "ask", "question", "allow", question)]
    hops.append(trace(
        "token", user, role, "assertion", GATEWAY_AUDIENCE, "allow",
        f"Person token for the front door. Audience {GATEWAY_AUDIENCE}. The agent does not keep it.",
    ))
    try:
        token, spiffe_id, reason, exchange_hops = exchange(user, groups, assertion, via_planner=via_planner)
    except Exception as exc:  # noqa: BLE001
        hops.append(trace("spire", user, role, "jwt-svid", "ap-agent", "error", str(exc)))
        record = present_refusal(user, groups, question, "ap-agent", str(exc), hops, display)
        remember(record)
        return record
    hops.extend(exchange_hops)
    if token is None:
        record = present_refusal(user, groups, question, spiffe_id, reason or "exchange refused", hops, display)
        remember(record)
        return record
    post_json(f"{GATEWAY}/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    hops.append(trace("initialize", user, role, "none", "mcp", "allow", "initialize does not check either token", spiffe_id))
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    hops.append(trace(
        "spire", user, role, "jwt-svid", spiffe_id, "allow",
        f"AP agent fetched a fresh workload JWT for the MCP call. Audience {GATEWAY_AUDIENCE}", spiffe_id,
    ))
    rule = rule_by_id(rule_id)
    _status, policy_doc = mcp("tools/call", token, svid, {"name": "search_policy", "arguments": {"query": question, "rule": rule_id}}, 2)
    policy, policy_err, policy_hops = tool_payload(policy_doc)
    if not policy_err and policy is not None:
        hops.append(trace(
            "token", user, role, "on-behalf-of", "mcp", "allow",
            f"search_policy on the resource door POST /mcp. DPoP token audience {RESOURCE_AUDIENCE}. Workload JWT matched act.",
            spiffe_id,
        ))
    hops.extend(policy_hops)
    if policy_err or policy is None:
        record = present_refusal(user, groups, question, spiffe_id, policy_err or "search_policy failed", hops, display)
        record["headline"] = "The question was refused"
        remember(record)
        return record
    match = None
    passages = policy.get("passages") or []
    sheet_headline = str(rule.get("when_declined") or "") if rule else ""
    sheet_ledger = "Not read."
    if passages and rule:
        # The agent has no connector file. What a filter may name comes from tools/list.
        _listed, listing = mcp("tools/list", token, svid, {}, 4)
        if _listed == 200:
            hops.append(trace(
                "token", user, role, "on-behalf-of", "mcp", "allow",
                f"tools/list on the resource door POST /mcp. DPoP token audience {RESOURCE_AUDIENCE}. Workload JWT matched act.",
                spiffe_id,
            ))
        columns = filter_columns(listing, str(passages[0]["tool"]))
        hops.append(trace(
            "tools/list", user, role, "tool", str(passages[0]["tool"]),
            "allow" if columns else "deny",
            "The agent read the filter schema from the gateway." if columns else "tools/list did not offer a filter for this tool.",
            spiffe_id,
        ))
        if not columns:
            record = present_refusal(user, groups, question, spiffe_id, "tools/list did not offer a filter for this tool", hops, display)
            record["headline"] = "The question was refused"
            remember(record)
            return record
        where, named_error = name_rows(question, columns)
        hops.append(trace(
            "model", user, role, "where", CHAT_MODEL,
            "allow" if where is not None else "deny",
            named_error or "The model named the rows. It did not receive the token or the workload JWT.",
        ))
        if named_error:
            record = present_answer(
                user, groups, question, spiffe_id, policy, None, "", named_error, hops,
                str(rule.get("when_unnamed") or ""), "Not read.", display,
            )
            remember(record)
            return record
        if where:
            match, match_err = _call_match(token, svid, passages[0]["tool"], where, hops, user, role, spiffe_id)
            if match_err and any(phrase in match_err for phrase in ("cannot filter", "is not a column", "does not take", "did not name")):
                where, named_error = name_rows(question, columns, match_err)
                if named_error or not where:
                    record = present_refusal(user, groups, question, spiffe_id, named_error or match_err, hops, display)
                    record["headline"] = "The ledger call was refused"
                    remember(record)
                    return record
                match, match_err = _call_match(token, svid, passages[0]["tool"], where, hops, user, role, spiffe_id)
            if match_err or match is None:
                record = present_refusal(user, groups, question, spiffe_id, match_err or f"{passages[0]['tool']} failed", hops, display)
                record["headline"] = "The ledger call was refused"
                remember(record)
                return record
            if match.get("found") is False:
                narrower = _without_absence(where)
                if narrower and narrower != where:
                    again, again_err = _call_match(token, svid, passages[0]["tool"], narrower, hops, user, role, spiffe_id)
                    if again and not again_err:
                        match = again
            sheet_headline = str(match.get("headline") or rule.get("when_missing") or "")
        else:
            sheet_headline = str(rule.get("when_unnamed") or "")
            sheet_ledger = "Not read. The question did not name a row."
    shown = _shown_rows(match)
    model_input = {"policy": without_hops(policy), "rows": shown, "headlines": _headlines(sheet_headline, shown)}
    explanation, model_error = explain(question, model_input)
    hops.append(trace(
        "model", user, role, "explanation", CHAT_MODEL,
        "allow" if explanation else "deny",
        model_error or "The model wrote the sentence. It did not receive the token or the workload JWT.",
    ))
    record = present_answer(
        user, groups, question, spiffe_id, policy, match, explanation, model_error, hops,
        sheet_headline, sheet_ledger, display,
    )
    if via_planner:
        record["asked"] = f"Asked by {record.get('display') or user} through the planner agent, then the AP agent"
        record["chain"] = "planner-agent → ap-agent"
    remember(record)
    return record


def product() -> dict:
    req = request.Request(f"{GATEWAY}/product")
    with request.urlopen(req, timeout=5) as resp:
        body = json.loads(resp.read().decode() or "{}")
    if not isinstance(body, dict):
        raise RuntimeError("product catalog is not an object")
    return body


def decisions(assertion: str | None = None, person: str = "auditor", groups: list[str] | None = None) -> list[dict]:
    token, _spiffe, reason, _hops = exchange(person, groups or AUDITOR[1], assertion)
    if token is None:
        return [{"headline": "The access log was refused", "payable": "not reached", "authorization": reason or "", "question": "", "person": "auditor", "agent": "ap-agent", "ledger": "", "clause": "", "facts": [], "explanation": "", "model_error": ""}]
    _status, _init = post_json(f"{GATEWAY}/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    _status, doc = mcp("tools/call", token, svid, {"name": "list_decisions", "arguments": {}}, 2)
    payload, err, _hops = tool_payload(doc)
    if err or payload is None:
        return [{"headline": "The access log was refused", "payable": "not reached", "authorization": err or "", "question": "", "person": "auditor", "agent": "ap-agent", "ledger": "", "clause": "", "facts": [], "explanation": "", "model_error": ""}]
    # The screen shows one row per question the agent recorded. list_decisions
    # proves the access group can read the gateway audit. The rows below are
    # those questions, with payable copied from the tool result.
    rows = []
    if DECISIONS.exists():
        for line in DECISIONS.read_text().splitlines():
            if line.strip():
                rows.append(json.loads(line))
    if not rows and not payload.get("decisions"):
        return []
    return list(reversed(rows))


def proxy_publish(method: str, path: str, query: str, body: bytes, content_type: str | None) -> tuple[int, str, bytes]:
    """Forward one browser call to the policy process. The caller stays uid 1001."""
    suffix = path[len("/policy"):] or "/"
    url = PUBLISH + suffix
    if query:
        url += "?" + query
    headers = {"Content-Type": content_type} if content_type else {}
    req = request.Request(url, data=body if method == "POST" else None, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.headers.get("Content-Type", "application/octet-stream"), resp.read()
    except error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type", "application/octet-stream"), exc.read()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} {fmt % args}", flush=True)

    def do_GET(self) -> None:  # noqa: N802
        path, _, query = self.path.partition("?")
        if self._policy(path, query, "GET"):
            return
        if path == "/health":
            self._json(200, {"status": "ok"})
            return
        if path == "/api/session":
            self._json(200, self._session_body())
            return
        if path == "/login":
            self._login()
            return
        if path == "/callback":
            self._callback()
            return
        if path == "/logout":
            self._logout()
            return
        if path == "/api/decisions":
            try:
                session = self._session()
                if login_configured() and session is None:
                    self._json(401, {"error": "login required"})
                    return
                if session is not None:
                    self._json(200, {"decisions": decisions(session["access_token"], session["sub"], session["groups"])})
                else:
                    self._json(200, {"decisions": decisions()})
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})
            return
        if path == "/api/product":
            try:
                self._json(200, product())
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})
            return
        if path == "/api/people":
            self._json(200, {
                "users": [
                    {"id": user_id, "group": group}
                    for user_id, groups in PEOPLE.items()
                    for group in groups
                ],
                "roles": list(ROLE_ORDER),
            })
            return
        self._file(path)

    def do_POST(self) -> None:  # noqa: N802
        path, _, query = self.path.partition("?")
        if self._policy(path, query, "POST"):
            return
        if self.path == "/api/connectors/reload":
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                self.rfile.read(length)
            err = reload_connectors()
            if err:
                self._json(400, {"error": err})
                return
            self._json(200, {"status": "ok"})
            return
        if self.path == "/api/rules/reload":
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                self.rfile.read(length)
            err = swap_rules(RULES)
            if err:
                self._json(400, {"error": err})
                return
            self._json(200, {"status": "ok", "rules": sorted(rule["id"] for rule in RULES.values())})
            return
        if self.path == "/api/people/reload":
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                self.rfile.read(length)
            err = reload_people()
            if err:
                self._json(400, {"error": err})
                return
            self._json(200, {"status": "ok", "users": list(PEOPLE)})
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/record":
            length = int(self.headers.get("Content-Length", "0"))
            try:
                payload = json.loads(self.rfile.read(length).decode() or "{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "body is not json"})
                return
            prompt = str(payload.get("prompt") or "").strip()
            if not prompt or len(prompt) > 500:
                self._json(400, {"error": "prompt is required"})
                return
            record_name = str(payload.get("record") or "").strip()
            from gateway.intake import record as record_prompt
            session = self._session()
            if login_configured() and session is None:
                self._json(401, {"error": "login required"})
                return
            try:
                if session is not None:
                    self._json(200, record_prompt(prompt, record_name, session["sub"], session["groups"], session["access_token"]))
                else:
                    self._json(200, record_prompt(prompt, record_name))
            except ConnectorError as exc:
                self._json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})
            return
        if path in {"/api/record/approve", "/api/record/deny", "/api/record/replay"}:
            length = int(self.headers.get("Content-Length", "0"))
            try:
                payload = json.loads(self.rfile.read(length).decode() or "{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "body is not json"})
                return
            approval_id = str(payload.get("approval_id") or "").strip()
            if not approval_id:
                self._json(400, {"error": "approval_id is required"})
                return
            from gateway.intake import confirm, replay
            session = self._session()
            if login_configured() and session is None:
                self._json(401, {"error": "login required"})
                return
            try:
                if path.endswith("/replay"):
                    self._json(200, replay(approval_id))
                else:
                    self._json(200, confirm(approval_id, deny=path.endswith("/deny")))
            except ConnectorError as exc:
                self._json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})
            return
        if path != "/api/ask":
            self._json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length).decode() or "{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "body is not json"})
            return
        user = str(payload.get("user") or "alice")
        question = str(payload.get("question") or "").strip()
        role = str(payload.get("role") or "").strip()
        assertion = None
        display = user
        session = self._session()
        if login_configured():
            if session is None:
                self._json(401, {"error": "login required"})
                return
            user = str(session["sub"])
            role = str(session["groups"][0])
            assertion = str(session["access_token"])
            display = str(session.get("display") or user)
        else:
            if user not in PEOPLE:
                self._json(400, {"error": "unknown person"})
                return
            if not role:
                role = PEOPLE[user][0]
            if role not in ROLES:
                self._json(400, {"error": "unknown role"})
                return
        if not question or len(question) > 500:
            self._json(400, {"error": "question is required"})
            return
        rule_id = str(payload.get("rule") or "").strip()
        if rule_by_id(rule_id) is None:
            self._json(400, {"error": "unknown rule"})
            return
        via_planner = bool(payload.get("via_planner"))
        try:
            self._json(200, ask(user, question, role, rule_id, assertion, display, via_planner))
        except Exception as exc:  # noqa: BLE001
            self._json(500, {"error": str(exc)})

    def _policy(self, path: str, query: str, method: str) -> bool:
        if path != "/policy" and not path.startswith("/policy/"):
            return False
        if path == "/policy":
            location = "/policy/" + (("?" + query) if query else "")
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        if ".." in path:
            self._json(404, {"error": "not found"})
            return True
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length) if method == "POST" and length else b""
        try:
            status, kind, payload = proxy_publish(method, path, query, body, self.headers.get("Content-Type"))
        except error.URLError as exc:
            self._json(502, {"error": f"The policy process is not reachable ({exc.reason})."})
            return True
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        return True

    def _file(self, path: str) -> None:
        name = "index.html" if path in {"", "/"} else path.lstrip("/")
        kind = {
            "index.html": "text/html; charset=utf-8",
            "app.js": "text/javascript; charset=utf-8",
            "styles.css": "text/css; charset=utf-8",
            "marifort-company-badge.png": "image/png",
        }.get(name)
        if "/" in name or kind is None:
            self._json(404, {"error": "not found"})
            return
        target = WEB_ROOT / name
        raw = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, status: int, body: dict) -> None:
        raw = json.dumps(body, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _session(self) -> dict | None:
        return session_from_cookie(self.headers.get("Cookie", ""))

    def _session_body(self) -> dict:
        session = self._session()
        if not login_configured():
            return {"login": False, "signed_in": False}
        if session is None:
            return {"login": True, "signed_in": False}
        return {
            "login": True,
            "signed_in": True,
            "person": session["sub"],
            "display": session.get("display") or session["sub"],
            "group": session["groups"][0],
        }

    def _login(self) -> None:
        if not login_configured():
            self._json(404, {"error": "login is not configured"})
            return
        try:
            location = login_redirect()
        except RuntimeError as exc:
            self._json(500, {"error": str(exc)})
            return
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()

    def _callback(self) -> None:
        query = self.path.partition("?")[2]
        try:
            cookie, err = finish_login(query)
        except Exception:
            self._json(401, {"error": "login token was refused"})
            return
        if err or cookie is None:
            self._json(401, {"error": err or "login token was refused"})
            return
        self.send_response(302)
        self.send_header("Set-Cookie", cookie_header(cookie))
        self.send_header("Location", "/")
        self.end_headers()

    def _logout(self) -> None:
        logout(self.headers.get("Cookie", ""))
        self.send_response(302)
        self.send_header("Set-Cookie", cookie_header("", clear=True))
        self.send_header("Location", "/")
        self.end_headers()


def main() -> None:
    if not login_configured() and not IDP_SECRET:
        raise SystemExit("set IDP_JWT_SECRET or ASK_OIDC_ISSUER")
    print("syndic web on :8787", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8787), Handler).serve_forever()


if __name__ == "__main__":
    main()
