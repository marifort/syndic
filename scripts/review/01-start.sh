#!/usr/bin/env bash
# Start the lab. Bootstrap when the gateway is not running.
# REVIEW_BOOTSTRAP=1 clears .state and starts over even if the gateway is up.
set -euo pipefail
source "$(dirname "$0")/common.sh"

if [[ "${REVIEW_BOOTSTRAP:-}" == 1 ]] || ! gateway_running; then
  if gateway_running; then
    echo "REVIEW_BOOTSTRAP=1. Clearing the lab and starting over."
  else
    echo "No gateway is running. Starting the lab."
  fi
  ./scripts/bootstrap.sh
else
  echo "Gateway is already running. Set REVIEW_BOOTSTRAP=1 to start over."
fi

wait_gateway
wait_web
echo "Lab is up at http://127.0.0.1:8787"
