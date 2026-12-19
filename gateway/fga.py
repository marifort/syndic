"""OpenFGA checks. The gateway asks. The model does not."""
from __future__ import annotations

import json
import os
from urllib import error, request

from gateway.failclosed import FGA_DOWN


def agent_object(workload_id: str) -> str:
    """The OpenFGA agent. A SPIFFE id uses its last path segment. A service account uses its name."""
    if workload_id.startswith("system:serviceaccount:"):
        return f"agent:{workload_id.rsplit(':', 1)[-1]}"
    name = workload_id.rstrip("/").split("/")[-1]
    return f"agent:{name}"


def allow(person: str, spiffe_id: str, user_relation: str, agent_relation: str, obj: str, word: str = "caller") -> tuple[bool, str]:
    user_ok, user_err = check(f"user:{person}", user_relation, obj)
    if user_err:
        return False, user_err
    agent_ok, agent_err = check(agent_object(spiffe_id), agent_relation, obj)
    if agent_err:
        return False, agent_err
    if user_ok and agent_ok:
        return True, f"{word} allowed on {obj}"
    if not user_ok:
        return False, f"{word} denied. {person} is not a member of an allowed group for {obj}"
    return False, f"{word} denied. {agent_object(spiffe_id)} cannot use {obj}"


def decide(
    person: str,
    spiffe_id: str,
    role: str,
    user_relation: str,
    agent_relation: str,
    group_relation: str,
    obj: str,
    word: str = "caller",
) -> tuple[bool, str, list[dict]]:
    """Check the presented role, then the computed permission, then the agent.

    Every check is returned, including the ones after a denial, so the log can
    show the user, the role, and the permission on each hop. An OpenFGA error
    stops the rest of the checks.
    """
    agent = agent_object(spiffe_id)
    planned = [
        (
            f"user:{person}",
            "member",
            f"group:{role}",
            f"{person} is a member of {role}",
            f"{word} denied. {person} is not a member of {role}",
        ),
        (
            f"group:{role}",
            group_relation,
            obj,
            f"{role} has {group_relation} on {obj}",
            f"{word} denied. {role} has no {group_relation} on {obj}",
        ),
        (
            f"user:{person}",
            user_relation,
            obj,
            f"{word} allowed on {obj}",
            f"{word} denied. {person} is not a member of an allowed group for {obj}",
        ),
        (
            agent,
            agent_relation,
            obj,
            f"{agent} may {agent_relation} {obj}",
            f"{word} denied. {agent} cannot use {obj}",
        ),
    ]
    hops: list[dict] = []
    first_deny = ""
    for subject, relation, target, allowed_detail, denied_detail in planned:
        ok, err = check(subject, relation, target)
        if err:
            hops.append(_hop(person, role, relation, target, "error", err, spiffe_id, subject))
            return False, err, hops
        detail = allowed_detail if ok else denied_detail
        hops.append(_hop(person, role, relation, target, "allow" if ok else "deny", detail, spiffe_id, subject))
        if not ok and not first_deny:
            first_deny = denied_detail
    if first_deny:
        return False, first_deny, hops
    return True, f"{word} allowed on {obj}", hops


def _hop(person: str, role: str, permission: str, obj: str, decision: str, detail: str, actor: str, subject: str) -> dict:
    return {
        "hop": "openfga",
        "user": person,
        "role": role,
        "permission": permission,
        "object": obj,
        "subject": subject,
        "actor": actor,
        "decision": decision,
        "detail": detail,
    }


def check(user: str, relation: str, obj: str) -> tuple[bool, str | None]:
    store = os.environ.get("FGA_STORE_ID", "")
    model = os.environ.get("FGA_MODEL_ID", "")
    base = os.environ.get("FGA_API_URL", "http://openfga:8080").rstrip("/")
    if not store or not model or store == "pending":
        return False, "OpenFGA is not configured"
    body = json.dumps({
        "tuple_key": {"user": user, "relation": relation, "object": obj},
        "authorization_model_id": model,
    }).encode()
    req = request.Request(f"{base}/stores/{store}/check", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=5) as resp:
            doc = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        if exc.code in {502, 503, 504}:
            return False, FGA_DOWN
        detail = exc.read().decode(errors="replace")[:240]
        return False, f"OpenFGA check failed: {detail}"
    except (error.URLError, TimeoutError):
        return False, FGA_DOWN
    return bool(doc.get("allowed")), None
