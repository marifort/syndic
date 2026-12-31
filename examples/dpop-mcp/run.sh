#!/usr/bin/env bash
# DPoP binding checks on the lab stack. Default bootstrap already sets BIND_DPOP.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "${ROOT}"

if ! docker compose ps --status running --services 2>/dev/null | grep -qx gateway; then
  echo "Start the lab first: ./scripts/bootstrap.sh" >&2
  exit 1
fi

bind="$(docker compose exec -T gateway printenv BIND_DPOP 2>/dev/null || true)"
case "${bind}" in
  1|true|yes|required) ;;
  *)
    echo "BIND_DPOP is off. Run ./scripts/bind-dpop.sh on, then rerun this example." >&2
    exit 1
    ;;
esac

docker compose -f docker-compose.yml -f examples/dpop-mcp/compose.yml up -d --no-deps web >/dev/null
for _ in $(seq 1 40); do
  if docker compose exec -T web python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health', timeout=2)" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "== DPoP-bound exchange and match_invoice"
docker compose exec -T web python3 /opt/example/dpop-mcp/dpop_client.py

echo "== Exchange without a DPoP proof must fail"
docker compose exec -T web python3 /opt/example/dpop-mcp/refuse_without_dpop.py

echo "== A second key must not use the bound token"
docker compose exec -T web python3 /opt/example/dpop-mcp/refuse_wrong_key.py

echo "PASS"
