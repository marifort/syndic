#!/usr/bin/env python3
"""A small agent that holds no credential for the target system.

This is what a customer's agent does on the wire. It has three inputs:

  1. A workload token from SPIRE (a JWT-SVID, two minutes). SPIRE names this
     program from its Unix uid. Nothing is stored on disk.
  2. A token for the person it acts for. The identity provider issues it. The
     agent reads it from standard input, once, and never writes it down.
  3. The gateway address.

It has no database password, no API key, no Vault token, and no key that can
sign a person. The only thing it can do with the database is ask the gateway
for one named tool.

Exit status: 0 when the gateway answered the tool call, 3 when the gateway
refused, 2 for anything unexpected. The last line printed is RESULT.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from urllib import error, request

from gateway.dpop_client import exchange_headers, mcp_headers

GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
SOCKET = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")
GATEWAY_AUDIENCE = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
RESOURCE_AUDIENCE = os.environ.get("RESOURCE_AUDIENCE", "syndic")
OLLAMA = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen2.5:7b")
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"

# The default question. It names one invoice by vendor and amount.
QUESTION = "Can we pay Northwind's packing-supplies invoice for 9800?"
SCRIPTED_CALL = {
    "name": "match_invoice",
    "arguments": {"where": [
        {"column": "vendor", "op": "contains", "value": "northwind"},
        {"column": "amount", "op": "eq", "value": 9800},
    ]},
}


def say(label: str, text: str) -> None:
    print(f"  {label:<10} {text}", flush=True)


def finish(code: int, outcome: str) -> None:
    print(f"RESULT {outcome}", flush=True)
    sys.exit(code)


def fetch_svid(audience: str) -> tuple[str, str]:
    proc = subprocess.run(
        ["spire-agent", "api", "fetch", "jwt", "-audience", audience, "-socketPath", SOCKET, "-output", "json"],
        check=False, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "workload api failed").strip())
    doc = json.loads(proc.stdout)
    for part in doc if isinstance(doc, list) else [doc]:
        if isinstance(part, dict) and isinstance(part.get("svid"), str):
            return part.get("spiffe_id", ""), part["svid"]
        items = part.get("svids") if isinstance(part, dict) else None
        if isinstance(items, list) and items:
            token = items[0].get("svid") or items[0].get("token")
            if token:
                return items[0].get("spiffe_id", ""), token
    raise RuntimeError("could not read an SVID")


def post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 60) -> tuple[int, dict]:
    merged = {"Content-Type": "application/json"}
    merged.update(headers or {})
    req = request.Request(url, data=json.dumps(payload).encode(), headers=merged)
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body or "{}")
        except json.JSONDecodeError:
            return exc.code, {"error_description": body[:300]}
    except error.URLError as exc:
        finish(2, f"error the gateway is not reachable: {exc.reason}")
        raise


def show_hops(hops: list) -> None:
    for item in hops:
        if not isinstance(item, dict):
            continue
        detail = str(item.get("detail") or "")
        if len(detail) > 92:
            detail = detail[:89] + "..."
        say(f"{item.get('hop', '?')}", f"{item.get('decision', '?'):<5} {item.get('permission', '')} on {item.get('object', '')}. {detail}")


def exchange(person_token: str, workload_token: str | None = None) -> tuple[str | None, str, str | None, list]:
    spiffe_id, svid = fetch_svid(GATEWAY_AUDIENCE)
    if workload_token is not None:
        svid, spiffe_id = workload_token, ""
    status, body = post_json(f"{GATEWAY}/oauth/token", {
        "grant_type": TOKEN_EXCHANGE,
        "subject_token": person_token,
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "actor_token": svid,
        "actor_token_type": "urn:ietf:params:oauth:token-type:jwt",
        "audience": RESOURCE_AUDIENCE,
    }, exchange_headers())
    hops = body.get("hops") if isinstance(body.get("hops"), list) else []
    if status != 200:
        return None, spiffe_id, str(body.get("error_description") or body.get("error") or f"http {status}"), hops
    return str(body.get("access_token") or ""), spiffe_id, None, hops


def mcp(method: str, token: str, params: dict | None = None) -> tuple[int, dict]:
    _spiffe, svid = fetch_svid(GATEWAY_AUDIENCE)
    body: dict = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    return post_json(f"{GATEWAY}/mcp", body, mcp_headers(token, svid))


def tool_result(doc: dict) -> tuple[dict | None, str | None, list]:
    if "error" in doc:
        err = doc.get("error") or {}
        data = err.get("data") if isinstance(err.get("data"), dict) else {}
        return None, str(err.get("message") or "tool failed"), data.get("hops") or []
    result = doc.get("result") or {}
    content = result.get("content") or []
    text = content[0].get("text") if content and isinstance(content[0], dict) else None
    if result.get("isError"):
        return None, str(text or "tool failed"), []
    if not isinstance(text, str):
        return None, "tool returned no result", []
    payload = json.loads(text)
    return payload, None, payload.get("hops") or []


def choose_with_model(tools: list[dict], earlier_error: str = "") -> dict | None:
    """Ask a local model to pick the tool and fill the arguments.

    The model sees the question, the tool list, and, on a second try, the
    gateway's refusal. It does not see the person's token, the workload token,
    or anything else this program holds.
    """
    catalog = [
        {"name": tool["name"], "description": tool.get("description", ""), "inputSchema": tool.get("inputSchema", {})}
        for tool in tools if tool["name"].startswith("match_")
    ]
    system = (
        "You choose one tool for a question. Return only a JSON object: "
        '{"name": <tool name>, "arguments": {...}}. '
        "Use only a tool from the list and only the columns its description names. "
        "A filter is an object with column, op, and value. op is eq or contains. "
        "Use contains for a text column with one word, and eq for a number column. "
        "Put every fact from the question into where. "
        "The only keys in arguments are where and, when the question gives the number, one integer id. "
        "Leave out any key you have no value for. Never send null or 0 for an id. "
        "If the field 'error' is not empty, it is the refusal of your last try. Fix that and answer again."
    )
    body = json.dumps({
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps({"question": QUESTION, "tools": catalog, "error": earlier_error})},
        ],
        "stream": False, "format": "json", "options": {"temperature": 0},
    }).encode()
    req = request.Request(f"{OLLAMA}/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=240) as resp:
            doc = json.loads(resp.read().decode())
        choice = json.loads(str((doc.get("message") or {}).get("content") or ""))
    except (error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        say("model", f"did not answer ({exc}). Falling back to the scripted call.")
        return None
    names = {tool["name"] for tool in catalog}
    if not isinstance(choice, dict) or choice.get("name") not in names or not isinstance(choice.get("arguments"), dict):
        say("model", f"returned something the agent will not send: {json.dumps(choice)[:120]}. Using the scripted call.")
        return None
    # Client hygiene, as agent frameworks do: an optional field the model left
    # null is left out. The gateway still checks every argument on its own.
    arguments = {key: value for key, value in choice["arguments"].items() if value is not None}
    return {"name": choice["name"], "arguments": arguments}


def forged_assertion(person: str, group: str) -> str:
    """What an agent with no signing key can do: sign with a guess."""
    def part(obj: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":")).encode()).rstrip(b"=").decode()
    now = int(time.time())
    head = part({"alg": "HS256", "typ": "JWT"})
    claims = part({"sub": person, "groups": [group], "aud": GATEWAY_AUDIENCE, "idtyp": "user", "iat": now, "exp": now + 600})
    sig = hmac.new(b"a-guess-at-the-key", f"{head}.{claims}".encode(), hashlib.sha256).digest()
    return f"{head}.{claims}." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--forge", metavar="PERSON", help="sign a person token with a guessed key instead of reading one")
    parser.add_argument("--with-model", action="store_true", help="let a local model choose the tool and arguments")
    parser.add_argument("--bad-workload", action="store_true", help="present a workload token SPIRE did not issue")
    args = parser.parse_args()

    if args.forge:
        person_token = forged_assertion(args.forge, "accounts-payable")
        say("person", f"no token from the identity provider. Signing one for {args.forge} with a guessed key.")
    else:
        person_token = sys.stdin.readline().strip()
        if not person_token:
            finish(2, "error no person token on standard input")
        say("person", "token read from standard input. Not stored.")

    workload_token = None
    if args.bad_workload:
        workload_token = "eyJhbGciOiJFUzI1NiJ9.e30.not-issued-by-spire"
        say("workload", "presenting a token SPIRE did not issue")
    try:
        token, spiffe_id, refusal, hops = exchange(person_token, workload_token)
    except RuntimeError as exc:
        finish(2, f"error SPIRE did not give this program a workload token: {exc}")
        return
    if spiffe_id:
        say("workload", spiffe_id)
    show_hops(hops)
    if token is None:
        say("gateway", f"refused the exchange: {refusal}")
        finish(3, f"refused exchange {refusal}")
        return
    say("gateway", "issued a two-minute delegated token for this person through this workload")

    status, listing = mcp("tools/list", token)
    tools = (listing.get("result") or {}).get("tools") if status == 200 else None
    if not isinstance(tools, list):
        finish(3, f"refused tools/list http {status}")
        return
    say("tools", ", ".join(tool["name"] for tool in tools))

    print(f"\n  question   {QUESTION}", flush=True)
    call = SCRIPTED_CALL
    attempts = 2 if args.with_model else 1
    earlier = ""
    payload = None
    for attempt in range(attempts):
        if args.with_model:
            say("model", f"{CHAT_MODEL} reads the question and the tool list. It never sees a token.")
            chosen = choose_with_model(tools, earlier)
            call = chosen or SCRIPTED_CALL
            if chosen:
                say("model", f"chose {json.dumps(call)}")
        say("call", f"{call['name']} {json.dumps(call['arguments'])}")
        status, doc = mcp("tools/call", token, {"name": call["name"], "arguments": call["arguments"]})
        payload, refusal, hops = tool_result(doc)
        show_hops(hops)
        if payload is not None:
            break
        say("gateway", f"refused or failed: {refusal}")
        earlier = str(refusal)
        if attempt + 1 < attempts:
            say("agent", "gives the refusal back to the model and tries once more")
    if payload is None:
        finish(3, f"refused tool {earlier}")
        return
    say("answer", f"{payload.get('headline')} (payable: {payload.get('payable')})")
    say("clause", str(payload.get("cite") or "")[:120])
    say("ledger", "Credential revoked before the result returned. Agent never saw it.")
    finish(0, f"allow {payload.get('headline')}")


if __name__ == "__main__":
    main()
