#!/usr/bin/env bash
# Add the three demo entities: vehicle, warehouse, and contract.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
"${DIR}/vehicle.sh"
"${DIR}/warehouse.sh"
"${DIR}/contract.sh"
echo "Vehicle, warehouse, and contract are loaded. Record a row, then ask."
