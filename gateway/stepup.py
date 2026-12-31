"""Step-up token for the lab write-binding example (RFC 9470-shaped).

A separate proof that the person completed step-up for one approval_id. Used only
when BIND_STEP_UP is set. Default bootstrap leaves it off.
"""
from __future__ import annotations

import os
import time

import jwt

STEP_UP_ALG = "HS256"
AMR = ["mfa", "otp"]


def step_up_secret() -> str:
    return os.environ.get("STEP_UP_SECRET", "").strip()


def bind_step_up() -> bool:
    return os.environ.get("BIND_STEP_UP", "").strip().lower() in {"1", "true", "yes", "required"}


def mint_step_up(person: str, approval_id: str, secret: str | None = None, ttl: int = 120) -> str:
    key = (secret or step_up_secret()).strip()
    if not key:
        raise ValueError("STEP_UP_SECRET is not configured")
    now = int(time.time())
    return jwt.encode(
        {
            "sub": person,
            "approval_id": approval_id,
            "amr": AMR,
            "acr": "step-up",
            "iat": now,
            "exp": now + ttl,
        },
        key,
        algorithm=STEP_UP_ALG,
    )


def verify_step_up(token: str, person: str, approval_id: str) -> str | None:
    secret = step_up_secret()
    if not secret:
        return "step-up is not configured"
    if not token or not token.strip():
        return "step-up token is required"
    try:
        claims = jwt.decode(
            token.strip(),
            secret,
            algorithms=[STEP_UP_ALG],
            options={"require": ["sub", "approval_id", "acr", "amr", "exp"]},
        )
    except jwt.PyJWTError:
        return "step-up token is invalid"
    if str(claims.get("sub") or "") != person:
        return "step-up token does not name this person"
    if str(claims.get("approval_id") or "") != approval_id:
        return "step-up token does not bind this approval"
    if claims.get("acr") != "step-up":
        return "step-up token acr is not step-up"
    amr = claims.get("amr") or []
    if not isinstance(amr, list) or "mfa" not in [str(item) for item in amr]:
        return "step-up token did not record MFA"
    return None