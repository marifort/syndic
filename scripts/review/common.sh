# Shared helpers for scripts/review. Source this file. Do not execute it.
review_root() {
  cd "$(dirname "${BASH_SOURCE[0]}")/../.."
  pwd
}

ROOT="$(review_root)"
cd "${ROOT}"

wait_gateway() {
  local _i
  for _i in $(seq 1 40); do
    if docker compose exec -T gateway python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9090/health', timeout=2)" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  echo "The gateway did not become healthy." >&2
  return 1
}

wait_web() {
  local _i
  for _i in $(seq 1 40); do
    if curl -sf "http://127.0.0.1:8787/health" >/dev/null; then
      return 0
    fi
    sleep 1
  done
  echo "The lab screen did not become healthy." >&2
  return 1
}

gateway_running() {
  docker compose ps --format '{{.Service}} {{.State}}' 2>/dev/null | grep -qx 'gateway running'
}

ask_alice() {
  local body
  body="$(curl -sf -X POST http://127.0.0.1:8787/api/ask \
    -H 'content-type: application/json' \
    -d '{"user":"alice","role":"accounts-payable","rule":"ap.pay","question":"Can we pay the Northwind packing supplies invoice for 9800?"}')"
  python3 -c 'import json,sys; body=json.loads(sys.argv[1]);
assert body.get("headline")=="Pay invoice 4411", body
assert body.get("payable")=="true", body
print("alice ok: Pay invoice 4411")' "${body}"
}
