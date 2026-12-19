#!/usr/bin/env bash
# Public key at GET /oauth/jwks, then Alice on the lab HMAC path.
set -euo pipefail
source "$(dirname "$0")/common.sh"
wait_gateway
wait_web

docker compose exec -T gateway python3 - <<'PY'
import json
import urllib.request
body = json.load(urllib.request.urlopen("http://127.0.0.1:9090/oauth/jwks", timeout=2))
keys = body.get("keys") or []
if not any(item.get("kid") == "syndic-obo" and item.get("alg") == "RS256" for item in keys):
    raise SystemExit(f"jwks missing syndic-obo: {body}")
print("jwks ok: syndic-obo RS256")
PY
docker compose exec -T gateway test -f /opt/app/state/obo-private.pem
ask_alice
