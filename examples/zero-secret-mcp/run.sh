#!/usr/bin/env bash
# Zero-secret MCP example. Runs on top of the lab stack.
#
#   ./scripts/bootstrap.sh                       once, to start the lab
#   ./examples/zero-secret-mcp/run.sh            the scripted agent
#   ./examples/zero-secret-mcp/run.sh --with-ollama   adds a scene where a model picks the tool
#
# Each scene checks its own outcome. The script exits 0 only when every
# scene ended the way it should.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "${ROOT}"

WITH_OLLAMA=0
for arg in "$@"; do
  case "${arg}" in
    --with-ollama) WITH_OLLAMA=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: ${arg}" >&2; exit 2 ;;
  esac
done

dc() { docker compose -f docker-compose.yml -f examples/zero-secret-mcp/compose.yml "$@"; }
FAILED=0
fail() { echo "  CHECK FAILED: $*"; FAILED=1; }
scene() { printf '\n== %s\n' "$*"; }
expect_exit() { # expected actual label
  if [[ "$1" != "$2" ]]; then fail "$3 (exit $2, expected $1)"; fi
}

if ! docker compose ps --status running --services 2>/dev/null | grep -qx gateway; then
  echo "The lab is not running. Start it first: ./scripts/bootstrap.sh" >&2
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
if [[ ! -f .state/audit.jsonl && ! -d .state ]]; then
  echo "No .state directory. Run ./scripts/bootstrap.sh" >&2
  exit 1
fi

echo "Starting the example containers."
dc up -d --no-deps agent legacy >/dev/null 2>&1 || { echo "Could not start the example containers." >&2; exit 1; }
trap 'dc rm -sf agent legacy idp >/dev/null 2>&1 || true' EXIT

# The values the lab holds as secrets. The scan looks for these by value.
# They are passed on standard input and are not stored in either container.
# The exchanged token is signed by the gateway key. That key is not one of these values.
secret_values() {
  sed -n 's/^IDP_JWT_SECRET=//p' conf/demo/gateway.env
  sed -n 's/^ *POSTGRES_PASSWORD: *//p' docker-compose.yml
  sed -n 's/^ *password=//p' scripts/setup_vault.sh | tr -d ' \\'
}

person_token() { # person group
  dc run --rm --no-deps -T idp "$1" "$2" 2>/dev/null
}

scene "1. Before: an agent with a login in its .env file"
dc exec -T legacy python3 /opt/legacy/legacy_agent.py || fail "legacy agent did not run"
echo "  Now look inside that container the way a reviewer, or an attacker, would:"
secret_values | dc exec -T legacy python3 /opt/example/scan.py
expect_exit 1 $? "scan of the legacy agent should find its login"

scene "2. After: the same question through the gate. Alice, accounts payable"
TOKEN="$(person_token alice accounts-payable)"
[[ -n "${TOKEN}" ]] || fail "could not get a person token from the identity stand-in"
printf '%s\n' "${TOKEN}" | dc exec -T agent python3 /opt/example/agent.py
expect_exit 0 $? "Alice's call should be answered"

scene "3. The database login that call used is gone"
ROLE="$(tr -d '\n' < .state/last_role.txt 2>/dev/null || true)"
if [[ -z "${ROLE}" ]]; then
  fail "no role recorded in .state/last_role.txt"
else
  COUNT="$(dc exec -T postgres psql -U payables -d payables -tA -c "SELECT count(*) FROM pg_roles WHERE rolname = '${ROLE}'" | tr -d '[:space:]')"
  echo "  Vault role ${ROLE}: ${COUNT} rows in pg_roles"
  [[ "${COUNT}" == "0" ]] || fail "the login still exists"
fi

scene "4. A person who may not use the tool: Bob, engineering"
TOKEN="$(person_token bob engineering)"
printf '%s\n' "${TOKEN}" | dc exec -T agent python3 /opt/example/agent.py
expect_exit 3 $? "Bob's call should be refused"

audit_lines() { wc -l < .state/audit.jsonl | tr -d ' '; }

scene "5. An agent that tries to sign a person itself"
BEFORE="$(audit_lines)"
dc exec -T agent python3 /opt/example/agent.py --forge alice
expect_exit 3 $? "a token signed with a guessed key should be refused"
if [[ "$(audit_lines)" -le "${BEFORE}" ]]; then
  fail "the refused sign-in was not written to the audit file"
else
  echo "  audit file: $(tail -n 1 .state/audit.jsonl | jq -c '{subject, actor: ((.actor // "") | split("/") | (last // "")), decision, reason}')"
fi

scene "5b. A program that is not a registered workload, with a real person token"
TOKEN="$(person_token alice accounts-payable)"
BEFORE="$(audit_lines)"
printf '%s\n' "${TOKEN}" | dc exec -T agent python3 /opt/example/agent.py --bad-workload
expect_exit 3 $? "a workload token SPIRE did not issue should be refused"
if [[ "$(audit_lines)" -le "${BEFORE}" ]]; then
  fail "the refused workload was not written to the audit file"
else
  echo "  audit file: $(tail -n 1 .state/audit.jsonl | jq -c '{subject, actor: ((.actor // "") | split("/") | (last // "")), decision, reason: (.reason | .[0:70])}')"
fi

if [[ "${WITH_OLLAMA}" == "1" ]]; then
  scene "6. A model chooses the tool (Ollama)"
  TOKEN="$(person_token alice accounts-payable)"
  printf '%s\n' "${TOKEN}" | dc exec -T agent python3 /opt/example/agent.py --with-model
  CODE=$?
  # A small model can invent arguments. The gate then refuses them and the
  # audit file says so. An answer and a refusal are both correct here. Only
  # a crash is a failure.
  if [[ "${CODE}" == "3" ]]; then
    echo "  The gate refused what the model produced. That is the gate working, not a failure of the example."
  else
    expect_exit 0 "${CODE}" "the model scene should end in an answer or a gateway refusal"
  fi
fi

scene "Look inside the zero-secret agent after all of that"
secret_values | dc exec -T agent python3 /opt/example/scan.py
SCAN=$?
expect_exit 0 "${SCAN}" "the zero-secret agent should hold nothing the scan can find"

scene "What the gate wrote down (the last decisions in its audit file)"
tail -n 4 .state/audit.jsonl | jq -c '{subject, actor: ((.actor // "") | split("/") | (last // "")), tool, decision, reason: (.reason // .authorization // "" | .[0:70])}'

echo
if [[ "${FAILED}" == "0" ]]; then
  echo "PASS. The agent held no long-lived credential for the target system."
  echo "      This is a scan of environment and files, not a proof. See the README."
  exit 0
fi
echo "FAIL. At least one scene did not end the way it should."
exit 1
