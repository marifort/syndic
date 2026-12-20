"""OIDC login for the lab Ask agent. The gateway does not run this login.

The person signs in at the issuer. This process keeps the access token and
presents it to the gateway as subject_token. HMAC remains the default lab
path when ASK_OIDC_ISSUER is unset.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from pathlib import Path
from urllib import error, parse, request

import jwt

from gateway.tokens import JwksCache, OIDC_ALGS, SUBJECT_OK

COOKIE = "syndic_ask"
PENDING: dict[str, dict] = {}
SESSIONS: dict[str, dict] = {}


def configured() -> bool:
    return bool(os.environ.get("ASK_OIDC_ISSUER", "").strip())


def _issuer() -> str:
    return os.environ.get("ASK_OIDC_ISSUER", "").strip().rstrip("/")


def _secret() -> str:
    secret = os.environ.get("ASK_LOGIN_SECRET", "").strip()
    if not secret:
        raise RuntimeError("set ASK_LOGIN_SECRET")
    return secret


def _jwks() -> JwksCache:
    issuer = _issuer()
    url = os.environ.get("ASK_OIDC_JWKS_URL", "").strip() or f"{issuer}/.well-known/openid-configuration"
    return JwksCache(url)


def seal(session_id: str, secret: str) -> str:
    sig = hmac.new(secret.encode(), session_id.encode(), hashlib.sha256).hexdigest()
    return f"{session_id}.{sig}"


def open_seal(value: str, secret: str) -> str | None:
    if "." not in value:
        return None
    session_id, sig = value.rsplit(".", 1)
    expected = hmac.new(secret.encode(), session_id.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return session_id


def cookie_header(value: str, clear: bool = False) -> str:
    if clear:
        return f"{COOKIE}=; HttpOnly; Path=/; SameSite=Lax; Max-Age=0"
    return f"{COOKIE}={value}; HttpOnly; Path=/; SameSite=Lax"


def session_from_cookie(header: str) -> dict | None:
    if not configured():
        return None
    secret = _secret()
    for part in header.split(";"):
        name, _, value = part.strip().partition("=")
        if name != COOKIE:
            continue
        session_id = open_seal(value, secret)
        if not session_id:
            return None
        session = SESSIONS.get(session_id)
        if not session:
            return None
        if int(session.get("exp") or 0) < int(time.time()):
            SESSIONS.pop(session_id, None)
            return None
        return session
    return None


def login_redirect() -> str:
    issuer = _issuer()
    client_id = os.environ.get("ASK_OIDC_CLIENT_ID", "").strip()
    redirect = os.environ.get("ASK_OIDC_REDIRECT_URI", "http://localhost:8787/callback").strip()
    authorize = os.environ.get("ASK_OIDC_AUTHORIZE_URL", "").strip()
    if not authorize:
        authorize = _default_authorize(issuer)
    if not client_id:
        raise RuntimeError("set ASK_OIDC_CLIENT_ID")
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    PENDING[state] = {"verifier": verifier, "exp": int(time.time()) + 600}
    scope = os.environ.get("ASK_OIDC_SCOPE", "openid profile").strip()
    query = parse.urlencode({
        "client_id": client_id,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": scope,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    return f"{authorize}?{query}"


def finish_login(query: str) -> tuple[str | None, str | None]:
    params = parse.parse_qs(query)
    state = (params.get("state") or [""])[0]
    code = (params.get("code") or [""])[0]
    pending = PENDING.pop(state, None)
    if not pending or int(pending.get("exp") or 0) < int(time.time()):
        return None, "login state is refused"
    if not code:
        return None, "login code is missing"
    token_url = os.environ.get("ASK_OIDC_TOKEN_URL", "").strip()
    issuer = _issuer()
    if not token_url:
        token_url = _default_token(issuer)
    redirect = os.environ.get("ASK_OIDC_REDIRECT_URI", "http://localhost:8787/callback").strip()
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect,
        "client_id": os.environ.get("ASK_OIDC_CLIENT_ID", "").strip(),
        "code_verifier": pending["verifier"],
    }
    secret = os.environ.get("ASK_OIDC_CLIENT_SECRET", "").strip()
    if secret:
        form["client_secret"] = secret
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    origin = _origin(redirect)
    if origin:
        # Entra SPA apps redeem the code only on a cross-origin request.
        headers["Origin"] = origin
    req = request.Request(
        token_url,
        data=parse.urlencode(form).encode(),
        headers=headers,
    )
    try:
        with request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        return None, _token_error(exc)
    except (error.URLError, TimeoutError, json.JSONDecodeError):
        return None, "login token was refused"
    access = str(body.get("access_token") or "")
    claims, err = read_access_token(access)
    if err or claims is None:
        return None, err or "login token was refused"
    session_id = secrets.token_urlsafe(24)
    SESSIONS[session_id] = {
        "access_token": access,
        "sub": claims["sub"],
        "groups": claims["groups"],
        "display": display_from_id_token(str(body.get("id_token") or ""), str(claims["sub"])),
        "exp": int(claims["exp"]),
    }
    try:
        write_lab_tuples(str(claims["sub"]), str(claims["groups"][0]))
    except (error.URLError, TimeoutError, OSError, RuntimeError):
        SESSIONS.pop(session_id, None)
        return None, "login directory write was refused"
    return seal(session_id, _secret()), None


def read_access_token(token: str) -> tuple[dict | None, str | None]:
    if token.count(".") != 2:
        return None, "login token was refused"
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        return None, "login token was refused"
    alg = str(header.get("alg") or "")
    if alg.strip().lower() == "none" or alg.upper().startswith("HS"):
        return None, "login token was refused"
    if alg not in OIDC_ALGS:
        return None, "login token was refused"
    cache = _jwks()
    kid = header.get("kid")
    key = cache.key_for(str(kid) if kid is not None else None)
    if key is None:
        cache.refresh()
        key = cache.key_for(str(kid) if kid is not None else None)
    if key is None:
        return None, "issuer keys are unavailable"
    audience = os.environ.get("ASK_OIDC_AUDIENCE", "").strip() or os.environ.get("IDP_AUDIENCE", "").strip()
    try:
        claims = jwt.decode(
            token,
            key.key,
            algorithms=OIDC_ALGS,
            audience=audience,
            issuer=_issuer(),
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
    except jwt.PyJWTError:
        return None, "login token was refused"
    subject = claims.get("sub")
    if not isinstance(subject, str) or SUBJECT_OK.fullmatch(subject) is None:
        return None, "subject is not a person id"
    groups = claims.get("groups")
    if isinstance(groups, str) and groups.strip():
        groups = [groups]
    if not isinstance(groups, list) or not groups or not all(isinstance(item, str) and item.strip() for item in groups):
        return None, "assertion has no group"
    claims = dict(claims)
    claims["groups"] = [str(item) for item in groups]
    return claims, None


def short_display_name(value: str) -> str:
    text = value.strip()
    if "@" in text:
        text = text.split("@", 1)[0].strip()
    return text


def display_from_id_token(token: str, fallback: str) -> str:
    claims = read_id_token(token)
    if not claims:
        return fallback
    for key in ("preferred_username", "email", "upn", "unique_name", "name"):
        raw = claims.get(key)
        if isinstance(raw, str) and raw.strip():
            short = short_display_name(raw)
            if short:
                return short
    return fallback


def read_id_token(token: str) -> dict | None:
    """Read the id token for the Ask header. The gateway still gets the access token."""
    if token.count(".") != 2:
        return None
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        return None
    alg = str(header.get("alg") or "")
    if alg.strip().lower() == "none" or alg.upper().startswith("HS"):
        return None
    if alg not in OIDC_ALGS:
        return None
    cache = _jwks()
    kid = header.get("kid")
    key = cache.key_for(str(kid) if kid is not None else None)
    if key is None:
        cache.refresh()
        key = cache.key_for(str(kid) if kid is not None else None)
    if key is None:
        return None
    audience = os.environ.get("ASK_OIDC_CLIENT_ID", "").strip()
    if not audience:
        return None
    try:
        claims = jwt.decode(
            token,
            key.key,
            algorithms=OIDC_ALGS,
            audience=audience,
            issuer=_issuer(),
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
    except jwt.PyJWTError:
        return None
    return dict(claims)


def write_lab_tuples(person: str, group: str) -> None:
    """Allow the signed-in person in the lab store. The gateway still calls check."""
    env_path = Path(os.environ.get("FGA_ENV_FILE", "/opt/app/state/fga.env"))
    api = os.environ.get("FGA_API_URL", "http://openfga:8080").rstrip("/")
    if not env_path.exists():
        return
    env = dict(line.split("=", 1) for line in env_path.read_text().splitlines() if "=" in line)
    store = env.get("FGA_STORE_ID", "")
    model = env.get("FGA_MODEL_ID", "")
    if not store or not model:
        return
    tuples = [
        {"user": f"user:{person}", "relation": "member", "object": f"group:{group}"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:console"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:search_policy"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:match_invoice"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:match_receipt"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:match_product"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:match_vehicle"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:record_invoice"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:record_product"},
        {"user": f"group:{group}", "relation": "allowed_group", "object": "tool:record_vehicle"},
        {"user": f"group:{group}", "relation": "reader_group", "object": "corpus:ap"},
    ]
    # OpenFGA rejects a batch if any delete is missing or any write already exists.
    # Login only needs these tuples present, so write them one by one.
    for item in tuples:
        _fga_write(api, store, model, "writes", [item])


def _origin(redirect: str) -> str:
    parts = parse.urlsplit(redirect)
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}"


def _token_error(exc: error.HTTPError) -> str:
    try:
        body = json.loads(exc.read().decode() or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "login token was refused"
    if not isinstance(body, dict):
        return "login token was refused"
    detail = str(body.get("error_description") or body.get("error") or "").strip()
    if not detail:
        return "login token was refused"
    return detail.split("\r\n", 1)[0][:240]


def _default_authorize(issuer: str) -> str:
    if issuer.endswith("/v2.0"):
        return issuer[: -len("/v2.0")] + "/oauth2/v2.0/authorize"
    if "microsoftonline.com" in issuer:
        return f"{issuer}/oauth2/v2.0/authorize"
    if "/oauth2/" in issuer:
        return f"{issuer}/v1/authorize"
    return f"{issuer}/oauth2/v1/authorize"


def _default_token(issuer: str) -> str:
    if issuer.endswith("/v2.0"):
        return issuer[: -len("/v2.0")] + "/oauth2/v2.0/token"
    if "microsoftonline.com" in issuer:
        return f"{issuer}/oauth2/v2.0/token"
    if "/oauth2/" in issuer:
        return f"{issuer}/v1/token"
    return f"{issuer}/oauth2/v1/token"


def _fga_write(api: str, store: str, model: str, action: str, tuples: list[dict]) -> None:
    body = json.dumps({"authorization_model_id": model, action: {"tuple_keys": tuples}}).encode()
    req = request.Request(
        f"{api}/stores/{store}/write",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with request.urlopen(req, timeout=5) as resp:
            resp.read()
    except error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode()
        except (OSError, UnicodeDecodeError):
            detail = ""
        if action == "writes" and ("already exists" in detail or "already existed" in detail):
            return
        if action != "deletes":
            raise RuntimeError("login directory write was refused") from exc


def logout(header: str) -> None:
    session = session_from_cookie(header)
    if session is None:
        return
    for session_id, item in list(SESSIONS.items()):
        if item is session:
            SESSIONS.pop(session_id, None)
