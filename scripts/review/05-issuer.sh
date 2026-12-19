#!/usr/bin/env bash
# Exchange a locally signed person token, then put the lab HMAC path back.
# This is a JWKS on 127.0.0.1 inside the gateway container. It is not a customer issuer.
set -euo pipefail
source "$(dirname "$0")/common.sh"
wait_gateway
wait_web

env_file="${ROOT}/conf/demo/gateway.env"
backup="${ROOT}/.state/review-gateway.env"
actor_file="${ROOT}/.state/review-actor.jwt"
changed=0

restore_lab() {
  if [[ "${changed}" -eq 1 && -f "${backup}" ]]; then
    cp "${backup}" "${env_file}"
    changed=0
    docker compose up -d --no-deps --force-recreate gateway
    wait_gateway
  fi
  rm -f "${backup}" "${actor_file}"
  docker compose exec -T -u 0 gateway rm -f \
    /opt/app/state/issuer-private.pem \
    /opt/app/state/issuer-jwks.json \
    /opt/app/state/review-actor.jwt >/dev/null 2>&1 || true
}

trap restore_lab EXIT

docker compose exec -T gateway python3 - <<'PY'
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from jwt.algorithms import RSAAlgorithm
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
Path("/opt/app/state/issuer-private.pem").write_bytes(key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption(),
))
jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
jwk.update({"kid": "lab-issuer", "use": "sig", "alg": "RS256"})
Path("/opt/app/state/issuer-jwks.json").write_text(json.dumps({"keys": [jwk]}))
print("wrote issuer-jwks.json")
PY

cp "${env_file}" "${backup}"
printf '\nIDP_ISSUER=https://lab.issuer.example\nIDP_JWKS_URL=http://127.0.0.1:8765/issuer-jwks.json\n' >> "${env_file}"
changed=1
docker compose up -d --no-deps --force-recreate gateway
wait_gateway
docker compose exec -d gateway python3 -m http.server 8765 --bind 127.0.0.1 --directory /opt/app/state

for _ in $(seq 1 20); do
  if docker compose exec -T gateway python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/issuer-jwks.json', timeout=2)" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
docker compose exec -T gateway python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/issuer-jwks.json', timeout=2)" >/dev/null

raw="$(docker compose exec -T -u 1001 web spire-agent api fetch jwt -audience pay-gateway -socketPath /opt/spire/sockets/agent/api.sock -output json)"
python3 -c 'import json,sys
raw=sys.stdin.read()
data=json.loads(raw)
parts=data if isinstance(data, list) else [data]
token=""
for part in parts:
    if not isinstance(part, dict):
        continue
    if isinstance(part.get("svid"), str):
        token=part["svid"]
        break
    items=part.get("svids")
    if isinstance(items, list) and items and isinstance(items[0], dict):
        token=items[0].get("svid") or items[0].get("token") or ""
        if token:
            break
if token.count(".") != 2:
    raise SystemExit("workload token is not a JWT")
sys.stdout.write(token)' <<<"${raw}" > "${actor_file}"

docker compose exec -T gateway python3 - <<'PY'
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
import jwt
from cryptography.hazmat.primitives.serialization import load_pem_private_key

def post(token, actor):
    body = json.dumps({
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "subject_token": token,
        "actor_token": actor,
        "audience": "syndic",
    }).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:9090/oauth/token",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())

actor = Path("/opt/app/state/review-actor.jwt").read_text().strip()
key = load_pem_private_key(Path("/opt/app/state/issuer-private.pem").read_bytes(), password=None)
now = int(time.time())
subject = jwt.encode(
    {"sub": "alice", "groups": ["accounts-payable"], "aud": "pay-gateway",
     "iss": "https://lab.issuer.example", "iat": now, "exp": now + 600},
    key, algorithm="RS256", headers={"kid": "lab-issuer"},
)
status, payload = post(subject, actor)
if status != 200 or "access_token" not in payload:
    raise SystemExit(f"issuer exchange failed: {status} {payload}")
print("issuer exchange ok")

hmac = jwt.encode(
    {"sub": "alice", "groups": ["accounts-payable"], "aud": "pay-gateway", "iat": now, "exp": now + 600},
    "syndic-idp-hmac-key-not-for-production-use", algorithm="HS256",
)
status, payload = post(hmac, actor)
if status == 200 or payload.get("error_description") != "HMAC is refused":
    raise SystemExit(f"HMAC was not refused: {status} {payload}")
print("hmac refused ok")

def b64(raw):
    import base64
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")

none = b64(b'{"alg":"none","typ":"JWT"}') + "." + b64(json.dumps(
    {"sub": "alice", "groups": ["accounts-payable"], "aud": "pay-gateway", "exp": now + 600}
).encode()) + "."
status, payload = post(none, actor)
if status == 200 or payload.get("error_description") != "alg none is refused":
    raise SystemExit(f"alg none was not refused: {status} {payload}")
print("alg none refused ok")
PY

restore_lab
trap - EXIT
wait_web
ask_alice
echo "issuer path ok, lab HMAC path restored"
