#!/usr/bin/env bash
# Apply db/migrations to the lab ledger with dbmate.
# Postgres has to be up. The next bootstrap already calls this.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

if ! docker compose ps --status running --services | grep -qx postgres; then
  echo "Postgres is not running. Start it with: docker compose up -d postgres" >&2
  exit 1
fi

NETWORK="$(docker inspect syndic-postgres-1 -f '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}}{{end}}')"
if [[ -z "${NETWORK}" ]]; then
  echo "Could not find the Postgres network." >&2
  exit 1
fi

echo "Applying migrations in db/migrations."
# Lab stand-in. Postgres password payables-lab. Not for production.
docker run --rm \
  --network "${NETWORK}" \
  -v "${ROOT}/db:/db" \
  -e DATABASE_URL="postgres://payables:payables-lab@postgres:5432/payables?sslmode=disable" \
  amacneil/dbmate:2.26.0 \
  --no-dump-schema \
  up
echo "Migrations are applied."
