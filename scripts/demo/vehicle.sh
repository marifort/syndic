#!/usr/bin/env bash
# Demo entity. A vehicle with a name is in the fleet.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec "${ROOT}/scripts/add_entity.sh" vehicle Vehicle vehicles van "in the fleet"
