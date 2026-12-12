#!/usr/bin/env bash
# Write a new ledger model, apply the table, and register the Vault role.
# Stops before anyone publishes.
#
#   ./scripts/add_model.sh product Product products
#   ./scripts/add_model.sh product Product products --write
#
# The directory editor publishes the tuples this command prints.
# The controller submits the rule, and the auditor publishes it.
# docs/NEW_MODEL.md is the long version.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

NAME="${1:-}"
NOUN="${2:-}"
TABLE="${3:-}"
WRITE="${4:-}"

if [[ ! "${NAME}" =~ ^[a-z][a-z0-9_]*$ ]] || [[ -z "${NOUN}" ]] || [[ ! "${TABLE}" =~ ^[a-z][a-z0-9_]*$ ]]; then
  echo "usage: ./scripts/add_model.sh <name> <Noun> <table> [--write]" >&2
  echo "example: ./scripts/add_model.sh product Product products --write" >&2
  exit 1
fi
if [[ -n "${WRITE}" && "${WRITE}" != "--write" ]]; then
  echo "The fourth argument is --write when Record should insert a row." >&2
  exit 1
fi

SYNDIC_ADD_MODEL=1 "${ROOT}/scripts/new_model.sh" "${NAME}" "${NOUN}" "${TABLE}" ${WRITE:+"${WRITE}"}
"${ROOT}/scripts/migrate.sh"
"${ROOT}/scripts/setup_vault.sh"

RESTART=()
while read -r service; do
  if [[ "${service}" == "gateway" || "${service}" == "web" ]]; then
    RESTART+=("${service}")
  fi
done < <(docker compose ps --status running --services)
if [[ ${#RESTART[@]} -gt 0 ]]; then
  docker compose restart "${RESTART[@]}"
  echo "Restarted ${RESTART[*]} so the new connector is read."
else
  echo "The gateway is not running. When it is up:"
  echo "  docker compose restart gateway web"
fi

echo
echo "The table is applied and the Vault role is registered. Two publishes remain."
echo
echo "1. On the Policy screen, as the directory editor, add these lines and publish them:"
echo "   - user: group:accounts-payable"
echo "     relation: allowed_group"
echo "     object: tool:match_${NAME}"
echo "   - user: agent:ap-agent"
echo "     relation: executor"
echo "     object: tool:match_${NAME}"
if [[ "${WRITE}" == "--write" ]]; then
  echo "   - user: group:accounts-payable"
  echo "     relation: allowed_group"
  echo "     object: tool:record_${NAME}"
  echo "   - user: agent:ap-agent"
  echo "     relation: executor"
  echo "     object: tool:record_${NAME}"
fi
echo
echo "2. On the Rules tab, the controller submits a rule whose record is ${NAME} and whose tool is match_${NAME}."
echo "   The auditor publishes that submitted copy."
echo "   Put the columns the rule judges in decide in connectors/${NAME}.yaml. The scaffold leaves decide empty."
echo
echo "The Connectors tab can edit connectors/${NAME}.yaml after that. Saving there reloads the gateway."
echo "This command does not publish the tuples or the rule."
