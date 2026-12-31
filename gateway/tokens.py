"""Person assertions and on-behalf-of tokens.

The person-token contract is environment, not an adapter. The lab signs the
person's assertion with IDP_JWT_SECRET. A deployment sets IDP_ISSUER and
leaves that secret unset. The gateway then checks issuer, audience, expiry,
and signature against a cached JWKS. alg none and HMAC are refused on that
path. docs/CONTRACTS.md is the full contract.

The gateway signs the exchanged token with a key only it holds. The public
key is published so another service can verify the token without the secret.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path
from urllib import error, request

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

HS256 = "HS256"
USER = "user"
OBO = "obo"
OBO_KID = "syndic-obo"
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
SUBJECT_OK = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
HMAC_ALGS = {"HS256", "HS384", "HS512"}
OIDC_ALGS = ["RS256", "PS256", "ES256", "ES384", "RS384"]
OBO_ALG = "RS256"
MAX_HOPS = 2


def mint_user_assertion(sub: str, groups: list[str], audience: str, secret: str, ttl: int = 600) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": sub, "groups": groups, "aud": audience, "idtyp": USER, "iat": now, "exp": now + ttl},
        secret,
        algorithm=HS256,
    )


def nest_act(actor: str, prior: dict | None = None) -> dict:
    node: dict = {"sub": actor}
    if prior:
        node["act"] = prior
    return node


def actor_chain(claims: dict) -> list[str]:
    found: list[str] = []
    node = claims.get("act")
    while isinstance(node, dict) and node.get("sub"):
        found.append(str(node["sub"]))
        node = node.get("act")
        if len(found) > MAX_HOPS + 1:
            break
    return found


def issue_obo(
    subject: str,
    actor: str,
    groups: list[str],
    audience: str,
    private_key,
    ttl: int = 120,
    prior_act: dict | None = None,
    jti: str | None = None,
    dpop_jkt: str | None = None,
) -> str:
    now = int(time.time())
    body: dict = {
        "sub": subject,
        "act": nest_act(actor, prior_act),
        "groups": groups,
        "aud": audience,
        "idtyp": USER,
        "grant": OBO,
        "jti": jti or uuid.uuid4().hex,
        "iat": now,
        "exp": now + ttl,
    }
    if dpop_jkt:
        body["cnf"] = {"jkt": dpop_jkt}
    return jwt.encode(
        body,
        private_key,
        algorithm=OBO_ALG,
        headers={"kid": OBO_KID},
    )


def ensure_signing_key(path: Path) -> tuple[object, dict]:
    """Load the gateway signing key, or write one. Returns the private key and the public JWK."""
    if path.exists():
        private = serialization.load_pem_private_key(path.read_bytes(), password=None)
    else:
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(private.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return private, public_jwk(private.public_key())


def public_jwk(public_key) -> dict:
    document = json.loads(RSAAlgorithm.to_jwk(public_key))
    document.update({"kid": OBO_KID, "use": "sig", "alg": OBO_ALG})
    return document


class JwksCache:
    """Issuer keys. Refresh on a timer, and once more when a key id is unknown."""

    def __init__(self, url: str, *, fetcher=None, ttl: int = 600, now=None) -> None:
        self.url = url
        self.fetcher = fetcher or fetch_jwks
        self.ttl = ttl
        self._now = now or time.time
        self._lock = threading.Lock()
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched = 0.0

    def key_for(self, kid: str | None) -> jwt.PyJWK | None:
        with self._lock:
            self._ensure()
            return self._pick(kid)

    def refresh(self) -> None:
        with self._lock:
            self._load()

    def _ensure(self) -> None:
        if self._keys and self._now() - self._fetched < self.ttl:
            return
        self._load()

    def _load(self) -> None:
        try:
            document = self.fetcher(self.url)
        except Exception as exc:
            raise RuntimeError("issuer keys are unavailable") from exc
        found: dict[str, jwt.PyJWK] = {}
        for entry in document.get("keys") or []:
            if not isinstance(entry, dict) or not entry.get("kid"):
                continue
            found[str(entry["kid"])] = jwt.PyJWK(entry)
        if not found:
            raise RuntimeError("issuer keys are unavailable")
        self._keys = found
        self._fetched = self._now()

    def _pick(self, kid: str | None) -> jwt.PyJWK | None:
        if kid and kid in self._keys:
            return self._keys[kid]
        if not kid and len(self._keys) == 1:
            return next(iter(self._keys.values()))
        return None


def fetch_jwks(url: str) -> dict:
    document = _fetch_json(url)
    if "keys" in document:
        return document
    jwks_uri = document.get("jwks_uri")
    if not isinstance(jwks_uri, str) or not jwks_uri:
        raise RuntimeError("issuer keys are unavailable")
    found = _fetch_json(jwks_uri)
    if "keys" not in found:
        raise RuntimeError("issuer keys are unavailable")
    return found


def read_subject_token(
    token: str,
    idp_secret: str,
    obo_public,
    gateway_audience: str,
    *,
    issuer: str = "",
    jwks: JwksCache | None = None,
) -> tuple[dict | None, str | None]:
    header, header_err = _header(token)
    if header_err or header is None:
        return None, header_err or "invalid subject token"
    alg = str(header.get("alg") or "")
    if _alg_none(alg):
        return None, "alg none is refused"
    if _signed_by_gateway(token, obo_public):
        return None, "token has already been exchanged"
    return read_person(token, header, idp_secret, gateway_audience, issuer=issuer, jwks=jwks)


def read_person(
    token: str,
    header: dict,
    hmac_secret: str,
    audience: str,
    *,
    issuer: str = "",
    jwks: JwksCache | None = None,
) -> tuple[dict | None, str | None]:
    alg = str(header.get("alg") or "")
    if _alg_none(alg):
        return None, "alg none is refused"
    if alg.upper() in HMAC_ALGS:
        if issuer or not hmac_secret:
            return None, "HMAC is refused"
        return _hmac_person(token, hmac_secret, audience)
    if alg not in OIDC_ALGS:
        return None, "invalid subject token"
    if not issuer or jwks is None:
        return None, "invalid subject token"
    return _oidc_person(token, header, audience, issuer, jwks)


def authorize_exchange(claims: dict, actor: str, requested_audience: str, *, resource_audience: str) -> str | None:
    if claims.get("idtyp") != USER:
        return "app-only token has no person"
    if claims.get("act"):
        return authorize_delegation(claims, actor, requested_audience, resource_audience=resource_audience)
    subject = claims.get("sub")
    if not isinstance(subject, str) or SUBJECT_OK.fullmatch(subject) is None:
        return "subject is not a person id"
    groups = claims.get("groups") or []
    if not isinstance(groups, list) or not groups:
        return "assertion has no group"
    if not actor:
        return "actor is missing"
    if requested_audience != resource_audience:
        return f"audience {requested_audience} is not {resource_audience!r}"
    return None


def authorize_delegation(claims: dict, actor: str, requested_audience: str, *, resource_audience: str) -> str | None:
    """A second hop. The person stays the subject. Authority may only move forward."""
    subject = claims.get("sub")
    if not isinstance(subject, str) or SUBJECT_OK.fullmatch(subject) is None:
        return "subject is not a person id"
    groups = claims.get("groups") or []
    if not isinstance(groups, list) or not groups:
        return "assertion has no group"
    if not actor:
        return "actor is missing"
    if requested_audience != resource_audience:
        return f"audience {requested_audience} is not {resource_audience!r}"
    chain = actor_chain(claims)
    if not chain:
        return "on-behalf-of token has no actor"
    if len(chain) >= MAX_HOPS:
        return "delegation depth exceeded"
    if actor in chain:
        return "actor is already in the delegation chain"
    return None


def verify_obo(token: str, public_key, resource_audience: str) -> tuple[dict | None, str | None]:
    header, header_err = _header(token)
    if header_err or header is None:
        return None, "not an on-behalf-of token"
    alg = str(header.get("alg") or "")
    if _alg_none(alg) or alg.upper() in HMAC_ALGS or alg != OBO_ALG:
        return None, "not an on-behalf-of token"
    kid = header.get("kid")
    if kid not in {None, OBO_KID}:
        return None, "not an on-behalf-of token"
    try:
        claims = jwt.decode(
            token,
            public_key,
            algorithms=[OBO_ALG],
            audience=resource_audience,
            options={"require": ["sub", "exp", "act", "groups", "jti"]},
        )
    except jwt.InvalidAudienceError:
        unverified = jwt.decode(token, options={"verify_signature": False})
        return None, f"audience {unverified.get('aud')} is not {resource_audience!r}"
    except jwt.PyJWTError:
        return None, "not an on-behalf-of token"
    if claims.get("grant") != OBO or claims.get("idtyp") != USER:
        return None, "not an on-behalf-of token"
    act = claims.get("act")
    if not isinstance(act, dict) or not act.get("sub"):
        return None, "on-behalf-of token has no actor"
    if not isinstance(claims.get("sub"), str) or SUBJECT_OK.fullmatch(claims["sub"]) is None:
        return None, "subject is not a person id"
    if not isinstance(claims.get("jti"), str) or not claims["jti"]:
        return None, "on-behalf-of token has no id"
    if len(actor_chain(claims)) > MAX_HOPS:
        return None, "delegation depth exceeded"
    return claims, None


def actor_matches(claims: dict, workload: str) -> str | None:
    act = claims.get("act") or {}
    if not isinstance(act, dict) or act.get("sub") != workload:
        return "actor does not match the workload"
    return None


def read_prior_obo(token: str, public_key, resource_audience: str) -> tuple[dict | None, str | None]:
    """A gateway-signed token presented as the subject of the next hop."""
    return verify_obo(token, public_key, resource_audience)


def _hmac_person(token: str, secret: str, audience: str) -> tuple[dict | None, str | None]:
    try:
        claims = jwt.decode(
            token, secret, algorithms=[HS256], audience=audience, options={"require": ["sub", "exp"]},
        )
    except jwt.InvalidAudienceError:
        unverified = jwt.decode(token, options={"verify_signature": False})
        return None, f"audience {unverified.get('aud')} is not {audience!r}"
    except jwt.ExpiredSignatureError:
        return None, "subject token expired"
    except jwt.PyJWTError:
        return None, "invalid subject token"
    groups, group_err = _groups(claims)
    if group_err or groups is None:
        return None, group_err or "assertion has no group"
    claims = dict(claims)
    claims["groups"] = groups
    return claims, None


def _oidc_person(
    token: str, header: dict, audience: str, issuer: str, jwks: JwksCache,
) -> tuple[dict | None, str | None]:
    kid = header.get("kid")
    if kid is not None:
        kid = str(kid)
    try:
        key = jwks.key_for(kid)
        if key is None:
            jwks.refresh()
            key = jwks.key_for(kid)
    except RuntimeError:
        return None, "issuer keys are unavailable"
    if key is None:
        return None, f"unknown signing key {kid!r}"
    try:
        claims = jwt.decode(
            token,
            key.key,
            algorithms=OIDC_ALGS,
            audience=audience,
            issuer=issuer,
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
    except jwt.InvalidIssuerError:
        unverified = jwt.decode(token, options={"verify_signature": False})
        return None, f"issuer {unverified.get('iss')} is not {issuer!r}"
    except jwt.InvalidAudienceError:
        unverified = jwt.decode(token, options={"verify_signature": False})
        return None, f"audience {unverified.get('aud')} is not {audience!r}"
    except jwt.ExpiredSignatureError:
        return None, "subject token expired"
    except jwt.PyJWTError:
        return None, "invalid subject token"
    idtyp = claims.get("idtyp")
    if idtyp is not None and idtyp != USER:
        return None, "app-only token has no person"
    subject = claims.get("sub")
    if not isinstance(subject, str) or SUBJECT_OK.fullmatch(subject) is None:
        return None, "subject is not a person id"
    groups, group_err = _groups(claims)
    if group_err or groups is None:
        return None, group_err or "assertion has no group"
    claims = dict(claims)
    claims["groups"] = groups
    claims["idtyp"] = USER
    return claims, None


def _groups(claims: dict) -> tuple[list[str] | None, str | None]:
    raw = claims.get("groups")
    if isinstance(raw, str) and raw.strip():
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        return None, "assertion has no group"
    if not all(isinstance(item, str) and item.strip() for item in raw):
        return None, "assertion has no group"
    return [str(item) for item in raw], None


def _signed_by_gateway(token: str, public_key) -> bool:
    if public_key is None:
        return False
    try:
        claims = jwt.decode(
            token,
            public_key,
            algorithms=[OBO_ALG],
            options={"verify_aud": False, "require": ["sub", "exp"]},
        )
    except jwt.PyJWTError:
        return False
    return claims.get("grant") == OBO or isinstance(claims.get("act"), dict)


def _header(token: str) -> tuple[dict | None, str | None]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        return None, "invalid subject token"
    if not isinstance(header, dict):
        return None, "invalid subject token"
    return header, None


def _alg_none(alg: str) -> bool:
    return alg.strip().lower() == "none"


def _fetch_json(url: str) -> dict:
    req = request.Request(url, headers={"Accept": "application/json"})
    try:
        with request.urlopen(req, timeout=5) as resp:
            document = json.loads(resp.read().decode())
    except (error.URLError, error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("issuer keys are unavailable") from exc
    if not isinstance(document, dict):
        raise RuntimeError("issuer keys are unavailable")
    return document


class StaticKeys:
    """A JWKS already on disk. Refresh is a no-op; the file is read at load."""

    def __init__(self, keys: dict[str, jwt.PyJWK]) -> None:
        self._keys = keys

    def key_for(self, kid: str | None) -> jwt.PyJWK | None:
        if kid and kid in self._keys:
            return self._keys[kid]
        if not kid and len(self._keys) == 1:
            return next(iter(self._keys.values()))
        return None

    def refresh(self) -> None:
        return None


def keys_from_document(document: dict) -> StaticKeys:
    found: dict[str, jwt.PyJWK] = {}
    for entry in document.get("keys") or []:
        if isinstance(entry, dict) and entry.get("kid"):
            found[str(entry["kid"])] = jwt.PyJWK(entry)
    return StaticKeys(found)
