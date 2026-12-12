#!/usr/bin/env bash
# Demo entity. A warehouse with a name is on the map.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec "${ROOT}/scripts/add_entity.sh" warehouse Warehouse warehouses dock "on the map"
