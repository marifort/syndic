#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "${ROOT}"

ENV_FILE="${ROOT}/conf/demo/gateway.env"
BACKUP="${ROOT}/.state/gateway.env.stepup-backup"
changed=0

restore() {
  if [[ "${changed}" -eq 1 && -f "${BACKUP}" ]]; then
    cp "${BACKUP}" "${ENV_FILE}"
    docker compose -f docker-compose.yml -f examples/step-up-record/compose.yml rm -sf mock-stepup >/dev/null 2>&1 || true
    docker compose up -d --no-deps gateway >/dev/null
    docker compose up -d --no-deps web >/dev/null 2>&1 || true
    changed=0
  fi
}
trap restore EXIT

if ! docker compose ps --status running --services 2>/dev/null | grep -qx gateway; then
  echo "Start the lab first: ./scripts/bootstrap.sh" >&2
  exit 1
fi

cp "${ENV_FILE}" "${BACKUP}"
changed=1
for kv in BIND_STEP_UP=1 STEP_UP_SECRET=lab-step-up-secret; do
  key="${kv%%=*}"
  val="${kv#*=}"
  if grep -q "^${key}=" "${ENV_FILE}"; then
    sed -i '' "s/^${key}=.*/${key}=${val}/" "${ENV_FILE}" 2>/dev/null || sed -i "s/^${key}=.*/${key}=${val}/" "${ENV_FILE}"
  else
    echo "${key}=${val}" >> "${ENV_FILE}"
  fi
done

docker compose -f docker-compose.yml -f examples/step-up-record/compose.yml up -d --no-deps mock-stepup web gateway >/dev/null
sleep 2

echo "== Record with step-up token on approve"
docker compose exec -T web python3 /opt/example/step-up-record/record_client.py

echo "== Approve without step-up must fail"

docker compose exec -T web python3 - <<'PY'
import json, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path
import jwt
from gateway.dpop_client import exchange_headers, mcp_headers

def secret():
    import os
    s = os.environ.get("IDP_JWT_SECRET", "").strip()
    if s:
        return s
    return "syndic-idp-hmac-key-not-for-production-use"
G = "http://gateway:9090"
now = int(time.time())
sub = jwt.encode({"sub": "alice", "groups": ["accounts-payable"], "aud": "pay-gateway", "idtyp": "user", "iat": now, "exp": now + 600}, secret(), algorithm="HS256")
def _svid():
    out = subprocess.run(["spire-agent", "api", "fetch", "jwt", "-audience", "pay-gateway", "-socketPath", "/opt/spire/sockets/agent/api.sock", "-output", "json"], capture_output=True, text=True).stdout
    doc = json.loads(out)
    for part in doc if isinstance(doc, list) else [doc]:
        items = part.get("svids") if isinstance(part, dict) else None
        if isinstance(items, list) and items:
            return items[0].get("svid") or items[0].get("token")
    raise SystemExit("no svid")
actor = _svid()
req = urllib.request.Request(f"{G}/oauth/token", data=json.dumps({"grant_type": "urn:ietf:params:oauth:grant-type:token-exchange", "subject_token": sub, "subject_token_type": "urn:ietf:params:oauth:token-type:access_token", "actor_token": actor, "audience": "syndic"}).encode(), headers={"Content-Type": "application/json", **exchange_headers()})
with urllib.request.urlopen(req) as resp:
    token = json.loads(resp.read())["access_token"]
args = {"invoice_id": 4900 + int(time.time()) % 50, "vendor": "northwind", "amount": 640, "po_id": 900}
def parse(doc):
    res = doc.get("result") or {}
    if res.get("isError"):
        return None, (res.get("content") or [{}])[0].get("text", "error")
    text = (res.get("content") or [{}])[0].get("text", "")
    try:
        return json.loads(text), None
    except json.JSONDecodeError:
        return {"text": text}, None

def mcp(arguments):
    req = urllib.request.Request(f"{G}/mcp", data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "record_invoice", "arguments": arguments}}).encode(), headers={"Content-Type": "application/json", **mcp_headers(token, actor)})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())

st, pending_doc = mcp(args)
if st != 200:
    print("RESULT failed pending", pending_doc, flush=True)
    sys.exit(1)
res, _ = parse(pending_doc)
aid = res.get("approval_id")
args2 = dict(args)
args2["approval_id"] = aid
code, denied_doc = mcp(args2)
_, msg = parse(denied_doc)
msg = msg or (denied_doc.get("error") or {}).get("message", "")
if code == 200 and not (denied_doc.get("result") or {}).get("isError"):
    print("RESULT failed approve should have been refused", flush=True)
    sys.exit(1)
if "step-up" not in str(msg).lower():
    print(f"RESULT unexpected refusal {msg}", flush=True)
    sys.exit(1)
print("RESULT refused approve without step-up ok", flush=True)
PY

echo "== A step-up token for another person or another approval must fail"
docker compose exec -T web python3 /opt/example/step-up-record/refuse_wrong_stepup.py

echo "PASS"
restore
trap - EXIT