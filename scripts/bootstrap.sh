#!/usr/bin/env bash
# SPIRE, Vault, OpenFGA, the gateway, and the web screen.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"
TD="syndic.example"
NODE_ID="spiffe://${TD}/node/laptop"

server() { docker compose exec -T spire-server /opt/spire/bin/spire-server "$@" -socketPath /opt/spire/sockets/server/api.sock; }

if docker ps --format '{{.Ports}}' | grep -q ':8211->'; then
  echo "Port 8211 is already published. Stop the other stack, then rerun." >&2
  exit 1
fi

echo "0. Clearing any previous run."
docker compose down -v --remove-orphans >/dev/null 2>&1 || true
rm -rf .state .env
rm -f policy/openfga/datastore.db policy/openfga/datastore.db-*
mkdir -p .state/bootstrap .state/out policy/openfga
chmod 777 .state .state/out policy/openfga
printf 'FGA_STORE_ID=pending\nFGA_MODEL_ID=pending\n' > .state/fga.env

echo "1. Building the image."
docker compose build gateway

echo "2. Starting SPIRE server."
JOIN_TOKEN=pending docker compose up -d --wait spire-server

echo "3. Exporting the CA bundle."
server bundle show > .state/bootstrap/bundle.pem

echo "4. Minting a join token."
TOKEN="$(server token generate -spiffeID "${NODE_ID}" -ttl 600 | awk '/Token:/ {print $2}')"
if [[ -z "${TOKEN}" ]]; then
  echo "Could not mint a join token." >&2
  exit 1
fi
echo "JOIN_TOKEN=${TOKEN}" > .env
# A JOIN_TOKEN already exported in the shell overrides .env. The agent must
# use the token just minted, or SPIRE rejects it and the process exits.
export JOIN_TOKEN="${TOKEN}"

echo "5. Starting the SPIRE agent, Postgres, Vault, and OpenFGA."
docker compose up -d spire-agent postgres vault openfga
for _ in $(seq 1 40); do
  if docker compose exec -T spire-agent /opt/spire/bin/spire-agent healthcheck \
       -socketPath /opt/spire/sockets/agent/api.sock >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
docker compose exec -T spire-agent /opt/spire/bin/spire-agent healthcheck \
  -socketPath /opt/spire/sockets/agent/api.sock
docker compose up -d --wait postgres vault openfga

echo "   Applying ledger migrations."
./scripts/migrate.sh

echo "6. Registering workloads by Unix uid."
server entry create -parentID "${NODE_ID}" -spiffeID "spiffe://${TD}/workload/ap-agent" \
  -selector unix:uid:1001 -jwtSVIDTTL 120 >/dev/null
server entry create -parentID "${NODE_ID}" -spiffeID "spiffe://${TD}/workload/notes-bot" \
  -selector unix:uid:1002 -jwtSVIDTTL 120 >/dev/null
server entry create -parentID "${NODE_ID}" -spiffeID "spiffe://${TD}/workload/pay-gateway" \
  -selector unix:uid:1003 -jwtSVIDTTL 120 >/dev/null
server entry create -parentID "${NODE_ID}" -spiffeID "spiffe://${TD}/workload/planner-agent" \
  -selector unix:uid:1004 -jwtSVIDTTL 120 >/dev/null

echo "   Waiting until uid 1003 can fetch an SVID."
for _ in $(seq 1 30); do
  if docker compose exec -T -u 1003 spire-agent /opt/spire/bin/spire-agent api fetch jwt \
       -audience bootstrap-probe -socketPath /opt/spire/sockets/agent/api.sock >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
docker compose exec -T -u 1003 spire-agent /opt/spire/bin/spire-agent api fetch jwt \
  -audience bootstrap-probe -socketPath /opt/spire/sockets/agent/api.sock >/dev/null

echo "7. Exporting JWT public keys for Vault."
server bundle show -format spiffe > .state/jwks.json
docker compose run -T --rm --no-deps --user 0 --entrypoint python3 gateway \
  /opt/app/gateway/jwk_to_pem.py /opt/app/state/jwks.json > .state/jwt-pub.pem
if ! grep -q "BEGIN PUBLIC KEY" .state/jwt-pub.pem; then
  echo "JWT public key export failed." >&2
  exit 1
fi

echo "8. Configuring Vault and OpenFGA."
./scripts/setup_vault.sh
python3 ./scripts/setup_fga.py

echo "9. Starting the gateway, the planner agent, the lab screen, and the policy screen."
docker compose up -d --wait gateway planner web publish
echo "Ask, Record, Decisions, and Policy at http://127.0.0.1:8787"
