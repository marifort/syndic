#!/usr/bin/env bash
# The same two jobs the GitHub workflow runs: unit tests, then the image build.
set -euo pipefail
source "$(dirname "$0")/common.sh"

venv="${REVIEW_VENV:-/tmp/syndic-review-venv}"
python3 -m venv "${venv}"
"${venv}/bin/pip" install -r requirements.txt
"${venv}/bin/python" -m unittest discover -s tests -v
docker build -t syndic .
echo "ci ok"
