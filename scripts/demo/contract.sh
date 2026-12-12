#!/usr/bin/env bash
# Demo entity. A contract with a name is on file.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec "${ROOT}/scripts/add_entity.sh" contract Contract contracts lease "on file"
