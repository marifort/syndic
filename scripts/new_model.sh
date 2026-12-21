#!/usr/bin/env bash
# Scaffold a new ledger model: a migration, a Vault role, and a connector file.
#
#   ./scripts/new_model.sh product Product products
#   ./scripts/new_model.sh product Product products --write
#
# ./scripts/add_model.sh runs this, applies the table, and registers the Vault role.
# docs/NEW_MODEL.md is the long version.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

NAME="${1:-}"
NOUN="${2:-}"
TABLE="${3:-}"
WRITE="${4:-}"

if [[ ! "${NAME}" =~ ^[a-z][a-z0-9_]*$ ]] || [[ -z "${NOUN}" ]] || [[ ! "${TABLE}" =~ ^[a-z][a-z0-9_]*$ ]]; then
  echo "usage: ./scripts/new_model.sh <name> <Noun> <table> [--write]" >&2
  echo "example: ./scripts/new_model.sh product Product products" >&2
  exit 1
fi
if [[ -n "${WRITE}" && "${WRITE}" != "--write" ]]; then
  echo "The fourth argument is --write when Record should insert a row." >&2
  exit 1
fi

ROLE="ap-${NAME}-match"
GROUP="ap_${NAME}"
GRANT_SQL="GRANT SELECT ON TABLE ${TABLE} TO ${GROUP};"
if [[ "${WRITE}" == "--write" ]]; then
  GRANT_SQL="GRANT SELECT, INSERT ON TABLE ${TABLE} TO ${GROUP};"
fi
STAMP="$(date -u +%Y%m%d%H%M%S)"
MIGRATION="db/migrations/${STAMP}_${NAME}.sql"
CONNECTOR="connectors/${NAME}.yaml"

if [[ -e "${CONNECTOR}" ]]; then
  echo "${CONNECTOR} already exists." >&2
  exit 1
fi

cat > "${MIGRATION}" <<EOF
-- migrate:up

CREATE TABLE ${TABLE} (
    id int PRIMARY KEY,
    name text NOT NULL
);

CREATE ROLE ${GROUP} NOLOGIN;
GRANT CONNECT ON DATABASE payables TO ${GROUP};
GRANT USAGE ON SCHEMA public TO ${GROUP};
${GRANT_SQL}
GRANT ${GROUP} TO vault WITH ADMIN OPTION;

-- migrate:down

REVOKE ${GROUP} FROM vault;
DROP ROLE IF EXISTS ${GROUP};
DROP TABLE IF EXISTS ${TABLE};
EOF

cat > "policies/${ROLE}.hcl" <<EOF
path "database/creds/${ROLE}" {
  capabilities = ["read"]
}

path "sys/leases/revoke" {
  capabilities = ["update"]
}

path "sys/leases/revoke/*" {
  capabilities = ["update"]
}
EOF

cat > "policies/${ROLE}.creation.sql" <<EOF
CREATE ROLE "{{name}}" WITH LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}' INHERIT;
GRANT ${GROUP} TO "{{name}}";
EOF

cat > "policies/${ROLE}.revocation.sql" <<EOF
REVOKE ${GROUP} FROM "{{name}}";
DROP ROLE IF EXISTS "{{name}}";
EOF

printf '%s %s %s\n' "${ROLE}" "${ROLE}.creation.sql" "${ROLE}.revocation.sql" >> policies/roles.list

RECORD_ROLE=""
if [[ "${WRITE}" == "--write" ]]; then
  RECORD_ROLE="ap-${NAME}-record"

  cat > "policies/${RECORD_ROLE}.hcl" <<EOF
path "database/creds/${RECORD_ROLE}" {
  capabilities = ["read"]
}

path "sys/leases/revoke" {
  capabilities = ["update"]
}

path "sys/leases/revoke/*" {
  capabilities = ["update"]
}
EOF

  cat > "policies/${RECORD_ROLE}.creation.sql" <<EOF
CREATE ROLE "{{name}}" WITH LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}' INHERIT;
GRANT ${GROUP} TO "{{name}}";
EOF

  cp "policies/${ROLE}.revocation.sql" "policies/${RECORD_ROLE}.revocation.sql"
  printf '%s %s %s\n' "${RECORD_ROLE}" "${RECORD_ROLE}.creation.sql" "${RECORD_ROLE}.revocation.sql" >> policies/roles.list
fi

cat > "${CONNECTOR}" <<EOF
name: ${NAME}
noun: ${NOUN}
argument: ${NAME}_id
vault_role: ${ROLE}
tables: ${TABLE}
sql: |
  SELECT id AS ${NAME}_id,
         name AS name
  FROM ${TABLE}
fields:
  - {name: ${NAME}_id, label: ${NOUN}}
  - {name: name, label: Name}
identify:
  - {name: name, type: text}
decide: []
EOF

if [[ -n "${RECORD_ROLE}" ]]; then
  cat >> "${CONNECTOR}" <<EOF
write:
  tool: record_${NAME}
  vault_role: ${RECORD_ROLE}
  table: ${TABLE}
  description: Insert one ${NOUN}.
  intro: The model fills in the ${NOUN}. A person approves those fields. Then the gateway writes the row and revokes the credential before the answer returns.
  headline: ${NOUN} {${NAME}_id} recorded
  probe: SELECT id FROM ${TABLE} LIMIT 1
  examples:
    - Record a ${NOUN} named pallet.
  columns:
    - {name: name, label: Name, type: text, required: true, hint: "the name"}
    - {name: ${NAME}_id, label: ${NOUN}, type: number, integer: true, assign: true, hint: "the number when the sentence gives one, otherwise null"}
  assign:
    column: ${NAME}_id
    lock: 100
    sql: SELECT COALESCE(MAX(id), 0) + 1 FROM ${TABLE}
  insert:
    sql: INSERT INTO ${TABLE} (id, name) VALUES (%s, %s)
    bind: [${NAME}_id, name]
    duplicate: ${NOUN} {${NAME}_id} is already in the ledger
EOF
fi

echo
echo "Wrote ${MIGRATION}"
echo "Wrote ${CONNECTOR}"
echo "Wrote policies/${ROLE}.hcl and the creation and revocation statements."
if [[ -n "${RECORD_ROLE}" ]]; then
  echo "Wrote policies/${RECORD_ROLE}.hcl for the insert."
fi
if [[ "${SYNDIC_ADD_MODEL:-}" == "1" ]]; then
  exit 0
fi
echo
echo "The usual command is ./scripts/add_model.sh ${NAME} ${NOUN} ${TABLE}${WRITE:+ ${WRITE}}"
echo "It applies the table, registers the Vault role, and restarts the gateway when it is up."
echo "Run the steps below only when you called this script alone. docs/NEW_MODEL.md explains each one."
echo
echo "1. Apply the table:"
echo "   ./scripts/migrate.sh"
echo
echo "2. Register the Vault role. This rewrites the gateway's allowed roles from policies/roles.list:"
echo "   ./scripts/setup_vault.sh"
echo
echo "3. On the Policy screen, as the directory editor, add these lines and publish them:"
echo "   - user: group:accounts-payable"
echo "     relation: allowed_group"
echo "     object: tool:match_${NAME}"
echo "   - user: agent:ap-agent"
echo "     relation: executor"
echo "     object: tool:match_${NAME}"
if [[ -n "${RECORD_ROLE}" ]]; then
  echo "   - user: group:accounts-payable"
  echo "     relation: allowed_group"
  echo "     object: tool:record_${NAME}"
  echo "   - user: agent:ap-agent"
  echo "     relation: executor"
  echo "     object: tool:record_${NAME}"
fi
echo
echo "4. On the Rules tab, the controller submits a rule whose record is ${NAME} and whose tool is match_${NAME}."
echo "   The auditor publishes that submitted copy."
echo "   Put the columns the rule judges in decide in ${CONNECTOR}. The scaffold leaves decide empty."
echo
echo "5. Restart the gateway so it reads the new connector file:"
echo "   docker compose restart gateway web"
echo
echo "The Policy screen, Connectors tab, can edit ${CONNECTOR} after that. Saving there reloads the gateway."
