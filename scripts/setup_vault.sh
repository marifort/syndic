#!/usr/bin/env bash
# Register every Vault database role named in policies/roles.list.
# A new model appends a line there. Run this again after that line exists.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

# Lab stand-in. The laptop Vault is in dev mode with root token root.
v() {
  docker compose exec -T \
    -e VAULT_ADDR=http://127.0.0.1:8200 \
    -e VAULT_TOKEN=root \
    vault vault "$@"
}

if [[ ! -f .state/jwt-pub.pem ]]; then
  echo "Missing .state/jwt-pub.pem. Run ./scripts/bootstrap.sh, which exports it." >&2
  exit 1
fi

docker compose cp .state/jwt-pub.pem vault:/tmp/jwt-pub.pem

ROLES=()
CREATIONS=()
REVOCATIONS=()
while read -r role creation revocation extra; do
  [[ -z "${role}" || "${role}" == \#* ]] && continue
  if [[ -n "${extra:-}" ]]; then
    echo "policies/roles.list: ${role} has too many fields" >&2
    exit 1
  fi
  if [[ ! -f "policies/${role}.hcl" || ! -f "policies/${creation}" || ! -f "policies/${revocation}" ]]; then
    echo "policies/roles.list: ${role} is missing its policy or its SQL" >&2
    exit 1
  fi
  ROLES+=("${role}")
  CREATIONS+=("${creation}")
  REVOCATIONS+=("${revocation}")
done < policies/roles.list

if [[ ${#ROLES[@]} -eq 0 ]]; then
  echo "policies/roles.list has no roles" >&2
  exit 1
fi

JOINED="$(IFS=,; echo "${ROLES[*]}")"
echo "Writing ${JOINED}."

for role in "${ROLES[@]}"; do
  docker compose cp "policies/${role}.hcl" "vault:/tmp/${role}.hcl"
  v policy write "${role}" "/tmp/${role}.hcl"
done

v auth enable jwt >/dev/null 2>&1 || true
v write auth/jwt/config "jwt_validation_pubkeys=@/tmp/jwt-pub.pem"
v write auth/jwt/role/pay-gateway \
  role_type=jwt \
  bound_audiences=vault.syndic.example \
  bound_subject="spiffe://syndic.example/workload/pay-gateway" \
  user_claim=sub \
  token_policies="${JOINED}" \
  token_ttl=2m \
  token_explicit_max_ttl=2m

echo "Configuring the database secrets engine."
v secrets enable database >/dev/null 2>&1 || true
# vault-lab-password is the lab stand-in for Vault's database account. Not for production.
v write database/config/payables \
  plugin_name=postgresql-database-plugin \
  allowed_roles="${JOINED}" \
  connection_url='postgresql://{{username}}:{{password}}@postgres:5432/payables?sslmode=disable' \
  username=vault \
  password=vault-lab-password

for i in "${!ROLES[@]}"; do
  role="${ROLES[$i]}"
  docker compose cp "policies/${CREATIONS[$i]}" "vault:/tmp/${role}.creation.sql"
  docker compose cp "policies/${REVOCATIONS[$i]}" "vault:/tmp/${role}.revocation.sql"
  v write "database/roles/${role}" \
    db_name=payables \
    "creation_statements=@/tmp/${role}.creation.sql" \
    "revocation_statements=@/tmp/${role}.revocation.sql" \
    default_ttl=2m \
    max_ttl=2m
done

for role in "${ROLES[@]}"; do
  JSON="$(v read -format=json "database/creds/${role}")"
  LEASE="$(jq -r .lease_id <<<"${JSON}")"
  USER="$(jq -r .data.username <<<"${JSON}")"
  v lease revoke "${LEASE}" >/dev/null
  echo "minted ${role} as ${USER} and revoked ${LEASE}"
done
