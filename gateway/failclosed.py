"""What a call does when Vault or OpenFGA does not answer.

The process stays up. /health does not call either service. A question is
refused, and the audit line carries that refusal. The check command prints
the same sentence.
"""
from __future__ import annotations

from urllib import error

VAULT_DOWN = "Vault is unavailable. The call is refused."
FGA_DOWN = "OpenFGA is unavailable. The call is refused."
CHECK_DOWN = "The refusal is written to the audit line."


def refusal_reason(exc: BaseException) -> str | None:
    """The stable refusal, or None when this failure is not a service being down."""
    text = str(exc)
    if text == VAULT_DOWN or text.startswith(VAULT_DOWN):
        return VAULT_DOWN
    if text == FGA_DOWN or text.startswith(FGA_DOWN):
        return FGA_DOWN
    if isinstance(exc, error.HTTPError) and exc.code in {502, 503, 504}:
        return _service(text)
    if isinstance(exc, (TimeoutError, error.URLError, ConnectionError)):
        return _service(text)
    return None


def check_line(reason: str) -> str:
    return f"{reason} {CHECK_DOWN}"


def block_record(
    subject: str, role: str, actor: str, gateway: str, tool: str, reason: str, hops: list,
) -> dict:
    """The audit line for a refused call. decision is block. No lease id."""
    return {
        "subject": subject,
        "role": role,
        "actor": actor,
        "gateway": gateway,
        "tool": tool,
        "decision": "block",
        "reason": reason,
        "authorization": reason,
        "vault_login": False,
        "hops": hops,
    }


def _service(text: str) -> str:
    lowered = text.lower()
    if "openfga" in lowered or "fga" in lowered:
        return FGA_DOWN
    return VAULT_DOWN
