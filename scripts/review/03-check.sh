#!/usr/bin/env bash
# python -m gateway check against the running lab.
set -euo pipefail
source "$(dirname "$0")/common.sh"
wait_gateway

out="$(docker compose exec -T gateway python -m gateway check --config conf/demo/check.yaml)"
printf '%s\n' "${out}"
printf '%s\n' "${out}" | grep -q "check ok"
printf '%s\n' "${out}" | grep -q "minted .* and revoked, query ran, stamped alice, absent from pg_roles"
echo "check ok"
