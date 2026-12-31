#!/usr/bin/env bash
# DPoP binding example on top of the lab stack. Does not change default bootstrap.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "${ROOT}"

ENV_FILE="${ROOT}/conf/demo/gateway.env"
BACKUP="${ROOT}/.state/gateway.env.dpop-backup"
changed=0

restore() {
  if [[ "${changed}" -eq 1 && -f "${BACKUP}" ]]; then
    cp "${BACKUP}" "${ENV_FILE}"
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
if grep -q '^BIND_DPOP=' "${ENV_FILE}"; then
  sed -i '' 's/^BIND_DPOP=.*/BIND_DPOP=1/' "${ENV_FILE}" 2>/dev/null || sed -i 's/^BIND_DPOP=.*/BIND_DPOP=1/' "${ENV_FILE}"
else
  echo 'BIND_DPOP=1' >> "${ENV_FILE}"
fi
if grep -q '^GATEWAY_HTTP_URL=' "${ENV_FILE}"; then
  sed -i '' 's|^GATEWAY_HTTP_URL=.*|GATEWAY_HTTP_URL=http://gateway:9090|' "${ENV_FILE}" 2>/dev/null || sed -i 's|^GATEWAY_HTTP_URL=.*|GATEWAY_HTTP_URL=http://gateway:9090|' "${ENV_FILE}"
else
  echo 'GATEWAY_HTTP_URL=http://gateway:9090' >> "${ENV_FILE}"
fi

docker compose -f docker-compose.yml -f examples/dpop-mcp/compose.yml up -d --no-deps web gateway >/dev/null
for _ in $(seq 1 40); do
  if docker compose exec -T gateway python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9090/health', timeout=2)" >/dev/null 2>&1; then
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
restore
trap - EXIT
