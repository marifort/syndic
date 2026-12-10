#!/usr/bin/env bash
# Build the connector form (JSON Forms) into web/publish/connector-form.js.
# The policy page loads that file. Run this after changing ui/src/form.jsx.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${ROOT}/ui"
if [[ ! -d node_modules ]]; then
  npm install
fi
npm run build
echo "Wrote web/publish/connector-form.js"
