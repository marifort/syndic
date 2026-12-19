#!/usr/bin/env bash
# Point the check at a closed port for Vault, then for OpenFGA.
set -euo pipefail
source "$(dirname "$0")/common.sh"
wait_gateway

vault_cfg="${ROOT}/.state/check-vault-down.yaml"
fga_cfg="${ROOT}/.state/check-fga-down.yaml"
cleanup() {
  rm -f "${vault_cfg}" "${fga_cfg}"
}
trap cleanup EXIT

python3 - "${ROOT}/conf/demo/check.yaml" "${vault_cfg}" "${fga_cfg}" <<'PY'
import pathlib, sys
source, vault_path, fga_path = sys.argv[1:]
text = pathlib.Path(source).read_text()
old = "addr: http://vault:8200"
if old not in text:
    raise SystemExit("conf/demo/check.yaml has no vault addr to replace")
pathlib.Path(vault_path).write_text(text.replace(old, "addr: http://127.0.0.1:9", 1))
fga = text.replace(old, 'addr: ""', 1).replace("url: http://openfga:8080", "url: http://127.0.0.1:9", 1)
pathlib.Path(fga_path).write_text(fga)
PY

expect_refuse() {
  local config="$1"
  local sentence="$2"
  local out status
  set +e
  out="$(docker compose exec -T gateway python -m gateway check --config "${config}")"
  status=$?
  set -e
  printf '%s\n' "${out}"
  if [[ "${status}" -eq 0 ]]; then
    echo "expected check failed for ${config}" >&2
    exit 1
  fi
  printf '%s\n' "${out}" | grep -F "refuse: ${sentence}" >/dev/null
  printf '%s\n' "${out}" | grep -F "check failed" >/dev/null
}

expect_refuse /opt/app/state/check-vault-down.yaml \
  "Vault is unavailable. The call is refused. The refusal is written to the audit line."
expect_refuse /opt/app/state/check-fga-down.yaml \
  "OpenFGA is unavailable. The call is refused. The refusal is written to the audit line."
echo "fail closed ok"
