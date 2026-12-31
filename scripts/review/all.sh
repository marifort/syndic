#!/usr/bin/env bash
# Run the review in order.
# REVIEW_BOOTSTRAP=1 clears .state and starts over even when the gateway is up.
# REVIEW_SKIP_CI=1 skips the unit tests and the image build.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${DIR}/../.." && pwd)"

"${DIR}/01-start.sh"
"${DIR}/02-lab.sh"
"${ROOT}/scripts/bind-dpop.sh" on
"${ROOT}/examples/dpop-mcp/run.sh"
"${DIR}/03-check.sh"
"${DIR}/04-fail-closed.sh"
"${DIR}/05-issuer.sh"

if [[ "${REVIEW_SKIP_CI:-}" == 1 ]]; then
  echo "REVIEW_SKIP_CI=1. Unit tests and the image build were skipped."
else
  "${DIR}/06-ci.sh"
fi
echo "Review finished."
