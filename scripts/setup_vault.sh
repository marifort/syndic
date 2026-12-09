#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

v() {
  docker compose exec -T \
    -e VAULT_ADDR=http://127.0.0.1:8200 \
    -e VAULT_TOKEN=root \
    vault vault "$@"
}

echo "Writing the database policy and the jwt auth method."
docker compose cp policies/ap-invoice-match.hcl vault:/tmp/ap-invoice-match.hcl
docker compose cp policies/ap-invoice-record.hcl vault:/tmp/ap-invoice-record.hcl
docker compose cp policies/ap-receipt-match.hcl vault:/tmp/ap-receipt-match.hcl
docker compose cp policies/creation.sql vault:/tmp/creation.sql
docker compose cp policies/revocation.sql vault:/tmp/revocation.sql
docker compose cp policies/record_creation.sql vault:/tmp/record_creation.sql
docker compose cp policies/record_revocation.sql vault:/tmp/record_revocation.sql
docker compose cp policies/receipt_creation.sql vault:/tmp/receipt_creation.sql
docker compose cp policies/receipt_revocation.sql vault:/tmp/receipt_revocation.sql
docker compose cp .state/jwt-pub.pem vault:/tmp/jwt-pub.pem

v policy write ap-invoice-match /tmp/ap-invoice-match.hcl
v policy write ap-invoice-record /tmp/ap-invoice-record.hcl
v policy write ap-receipt-match /tmp/ap-receipt-match.hcl
v auth enable jwt >/dev/null 2>&1 || true
v write auth/jwt/config "jwt_validation_pubkeys=@/tmp/jwt-pub.pem"
v write auth/jwt/role/pay-gateway \
  role_type=jwt \
  bound_audiences=vault.syndic.example \
  bound_subject="spiffe://syndic.example/workload/pay-gateway" \
  user_claim=sub \
  token_policies="ap-invoice-match,ap-invoice-record,ap-receipt-match" \
  token_ttl=2m \
  token_explicit_max_ttl=2m

echo "Configuring the database secrets engine."
v secrets enable database >/dev/null 2>&1 || true
v write database/config/payables \
  plugin_name=postgresql-database-plugin \
  allowed_roles="ap-invoice-match,ap-invoice-record,ap-receipt-match" \
  connection_url='postgresql://{{username}}:{{password}}@postgres:5432/payables?sslmode=disable' \
  username=vault \
  password=vault-lab-password
v write database/roles/ap-invoice-match \
  db_name=payables \
  "creation_statements=@/tmp/creation.sql" \
  "revocation_statements=@/tmp/revocation.sql" \
  default_ttl=2m \
  max_ttl=2m
v write database/roles/ap-invoice-record \
  db_name=payables \
  "creation_statements=@/tmp/record_creation.sql" \
  "revocation_statements=@/tmp/record_revocation.sql" \
  default_ttl=2m \
  max_ttl=2m
v write database/roles/ap-receipt-match \
  db_name=payables \
  "creation_statements=@/tmp/receipt_creation.sql" \
  "revocation_statements=@/tmp/receipt_revocation.sql" \
  default_ttl=2m \
  max_ttl=2m

JSON="$(v read -format=json database/creds/ap-invoice-match)"
LEASE="$(jq -r .lease_id <<<"${JSON}")"
USER="$(jq -r .data.username <<<"${JSON}")"
v lease revoke "${LEASE}" >/dev/null
echo "engine check: minted ${USER} and revoked ${LEASE}"
JSON="$(v read -format=json database/creds/ap-invoice-record)"
LEASE="$(jq -r .lease_id <<<"${JSON}")"
USER="$(jq -r .data.username <<<"${JSON}")"
v lease revoke "${LEASE}" >/dev/null
echo "record check: minted ${USER} and revoked ${LEASE}"
JSON="$(v read -format=json database/creds/ap-receipt-match)"
LEASE="$(jq -r .lease_id <<<"${JSON}")"
USER="$(jq -r .data.username <<<"${JSON}")"
v lease revoke "${LEASE}" >/dev/null
echo "receipt check: minted ${USER} and revoked ${LEASE}"
