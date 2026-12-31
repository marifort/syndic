#!/usr/bin/env bash
# Set BIND_DPOP on the laptop lab. on binds the exchanged token. off leaves a bearer token.
# Writes conf/demo/gateway.env and conf/demo/web.env, then recreates gateway, planner, and web.
# BIND_DPOP_SKIP_RECREATE=1 writes the files and leaves the running containers as they are.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}"

GATEWAY_ENV="${ROOT}/conf/demo/gateway.env"
WEB_ENV="${ROOT}/conf/demo/web.env"
MODE="${1:-}"

usage() {
  echo "Usage: ./scripts/bind-dpop.sh on|off|status" >&2
  exit 1
}

set_kv() {
  local file="$1"
  local key="$2"
  local val="$3"
  if grep -q "^${key}=" "${file}"; then
    if sed --version >/dev/null 2>&1; then
      sed -i "s|^${key}=.*|${key}=${val}|" "${file}"
    else
      sed -i '' "s|^${key}=.*|${key}=${val}|" "${file}"
    fi
  else
    printf '\n%s=%s\n' "${key}" "${val}" >> "${file}"
  fi
}

current() {
  awk -F= '/^BIND_DPOP=/{print $2; exit}' "${GATEWAY_ENV}"
}

if [[ "${MODE}" == "status" ]]; then
  value="$(current)"
  if [[ -z "${value}" ]]; then
    echo "BIND_DPOP is unset. The exchanged token is a bearer token."
  else
    echo "BIND_DPOP=${value}"
  fi
  exit 0
fi

if [[ "${MODE}" != "on" && "${MODE}" != "off" ]]; then
  usage
fi

if [[ ! -f "${GATEWAY_ENV}" || ! -f "${WEB_ENV}" ]]; then
  echo "Missing conf/demo/gateway.env or conf/demo/web.env" >&2
  exit 1
fi

if [[ "${MODE}" == "on" ]]; then
  value=1
else
  value=0
fi

set_kv "${GATEWAY_ENV}" "BIND_DPOP" "${value}"
set_kv "${WEB_ENV}" "BIND_DPOP" "${value}"
set_kv "${GATEWAY_ENV}" "GATEWAY_HTTP_URL" "http://gateway:9090"
set_kv "${WEB_ENV}" "GATEWAY_HTTP_URL" "http://gateway:9090"

if [[ "${BIND_DPOP_SKIP_RECREATE:-}" != 1 ]] && docker compose ps --status running --services 2>/dev/null | grep -qx gateway; then
  docker compose up -d --force-recreate --no-deps --wait gateway planner web
fi

if [[ "${MODE}" == "on" ]]; then
  echo "BIND_DPOP=1. Ask and Record send a DPoP proof. The sequence names the bind."
else
  echo "BIND_DPOP=0. The exchanged token is a bearer token. The sequence has no DPoP hop."
fi
