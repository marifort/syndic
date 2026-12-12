#!/usr/bin/env bash
# Create a ledger entity and the rule that accepts a present name.
#
#   ./scripts/add_entity.sh vehicle Vehicle vehicles van "in the fleet"
#
# This runs add_model.sh --write, grants the two tools, and writes the rule.
# When the policy screen is up, it publishes the tuples as the directory
# editor. The gateway then reloads the rule file this script wrote. Record
# and Ask stay on the screen. A rule a person edits still goes through the
# controller and the auditor.
# docs/NEW_MODEL.md#vehicle-step-by-step is the same work by hand.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

NAME="${1:-}"
NOUN="${2:-}"
TABLE="${3:-}"
SAMPLE="${4:-}"
PLACE="${5:-}"

if [[ ! "${NAME}" =~ ^[a-z][a-z0-9_]*$ ]] || [[ -z "${NOUN}" ]] || [[ ! "${TABLE}" =~ ^[a-z][a-z0-9_]*$ ]] || [[ ! "${SAMPLE}" =~ ^[a-z][a-z0-9_]*$ ]] || [[ -z "${PLACE}" ]]; then
  echo "usage: ./scripts/add_entity.sh <name> <Noun> <table> <sample> <place>" >&2
  echo "example: ./scripts/add_entity.sh vehicle Vehicle vehicles van \"in the fleet\"" >&2
  exit 1
fi

WORD="$(printf '%s' "${NOUN}" | tr '[:upper:]' '[:lower:]')"
"${ROOT}/scripts/add_model.sh" "${NAME}" "${NOUN}" "${TABLE}" --write
set +e
python3 "${ROOT}/scripts/finish_entity.py" "${NAME}" "${NOUN}" "${TABLE}" "${SAMPLE}" "${PLACE}"
FINISH=$?
set -e

RULE="rules/ap.${NAME}.yaml"
if [[ -f "${RULE}" ]] && docker compose ps --status running --services | grep -qx gateway; then
  if ! docker compose exec -T gateway python -c "from gateway.rules import read_rules; read_rules()"; then
    rm -f "${RULE}"
    echo "Removed ${RULE} because the fixtures did not pass. The table and the connector remain." >&2
    exit 1
  fi
  docker compose exec -T gateway python -c "
import urllib.request
request = urllib.request.Request('http://127.0.0.1:9090/rules/reload', data=b'{}', method='POST')
with urllib.request.urlopen(request, timeout=30) as response:
    print(response.read().decode())
"
  if docker compose ps --status running --services | grep -qx web; then
    docker compose exec -T gateway python -c "
import urllib.request
request = urllib.request.Request('http://web:8787/api/rules/reload', data=b'{}', method='POST')
with urllib.request.urlopen(request, timeout=30) as response:
    print(response.read().decode())
"
  fi
  echo "The rule ap.${NAME} is loaded. On Record, send: Record a ${NOUN} named ${SAMPLE}."
  echo "On Ask, choose ap.${NAME} and send: Is there a ${WORD} named ${SAMPLE}?"
elif [[ -f "${RULE}" ]]; then
  echo "The gateway is not running. When it is up, it loads ${RULE}."
fi
exit "${FINISH}"
