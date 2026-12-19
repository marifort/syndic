"""OpenFGA writes for the policy screen.

A review runs the assertions on a throwaway store. A tuple publish then writes
the current store. A model publish does not.
"""
from __future__ import annotations

import json
import os
from urllib import error, request

from gateway.authz_data import EXPECT
from gateway.failclosed import FGA_DOWN


class FgaError(Exception):
    pass


def api_url() -> str:
    return os.environ.get("FGA_API_URL", "http://127.0.0.1:8090").rstrip("/")


def live_store() -> tuple[str, str]:
    store = os.environ.get("FGA_STORE_ID", "")
    model = os.environ.get("FGA_MODEL_ID", "")
    if not store or not model or store == "pending" or model == "pending":
        raise FgaError("OpenFGA is not configured")
    return store, model


def call(method: str, path: str, payload: dict | None = None, base: str | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    req = request.Request(
        (base or api_url()) + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode()
    except error.HTTPError as exc:
        if exc.code in {502, 503, 504}:
            raise FgaError(FGA_DOWN) from exc
        detail = exc.read().decode(errors="replace")[:400]
        raise FgaError(f"{method} {path} failed: {detail}") from exc
    except (error.URLError, TimeoutError) as exc:
        raise FgaError(FGA_DOWN) from exc
    return json.loads(raw or "{}")


def read_model(store: str, model: str) -> dict:
    body = call("GET", f"/stores/{store}/authorization-models/{model}")
    document = body.get("authorization_model") or body
    return model_document(document)


def read_tuples(store: str) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    token = ""
    while True:
        payload: dict = {"page_size": 100}
        if token:
            payload["continuation_token"] = token
        body = call("POST", f"/stores/{store}/read", payload)
        for item in body.get("tuples") or []:
            key = item.get("key") or item
            found.append((str(key.get("user") or ""), str(key.get("relation") or ""), str(key.get("object") or "")))
        token = str(body.get("continuation_token") or "")
        if not token:
            return found


def sync_tuples(store: str, model: str, desired: list[tuple[str, str, str]]) -> None:
    live = set(read_tuples(store))
    want = set(desired)
    add = sorted(want - live)
    remove = sorted(live - want)
    if not add and not remove:
        return
    body: dict = {"authorization_model_id": model}
    if add:
        body["writes"] = {"tuple_keys": [_key(item) for item in add]}
    if remove:
        body["deletes"] = {"tuple_keys": [_key(item) for item in remove]}
    for payload in _split_write(body):
        call("POST", f"/stores/{store}/write", payload)


def trial(model_doc: dict, tuples: list[tuple[str, str, str]], expectations: list | None = None) -> list[str]:
    """Run the assertions on a store the gateway is not using. Delete that store after."""
    store = ""
    try:
        store = str(call("POST", "/stores", {"name": "syndic-review"}).get("id") or "")
        if not store:
            return ["OpenFGA did not return a review store"]
        model = str(call("POST", f"/stores/{store}/authorization-models", model_document(model_doc)).get("authorization_model_id") or "")
        if not model:
            return ["OpenFGA did not accept the model"]
        for chunk in _chunks([_key(item) for item in tuples]):
            call("POST", f"/stores/{store}/write", {
                "authorization_model_id": model,
                "writes": {"tuple_keys": chunk},
            })
        return assertion_failures(store, model, expectations or EXPECT)
    except FgaError as exc:
        return [str(exc)]
    finally:
        if store:
            try:
                call("DELETE", f"/stores/{store}")
            except FgaError:
                pass


def assertion_failures(store: str, model: str, expectations: list) -> list[str]:
    failures = []
    for user, relation, obj, expected in expectations:
        try:
            allowed = call("POST", f"/stores/{store}/check", {
                "authorization_model_id": model,
                "tuple_key": {"user": user, "relation": relation, "object": obj},
            }).get("allowed")
        except FgaError as exc:
            failures.append(str(exc))
            continue
        if bool(allowed) is not expected:
            word = "allow" if expected else "deny"
            failures.append(f"{user} {relation} {obj} returned {allowed}, expected {word}")
    return failures


def model_document(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise FgaError("the model is not a JSON object")
    if "schema_version" not in raw or "type_definitions" not in raw:
        raise FgaError("the model needs schema_version and type_definitions")
    return {"schema_version": raw["schema_version"], "type_definitions": raw["type_definitions"]}


def _chunks(items: list, size: int = 80) -> list[list]:
    return [items[offset:offset + size] for offset in range(0, len(items), size)] or []


def _split_write(body: dict) -> list[dict]:
    writes = (body.get("writes") or {}).get("tuple_keys") or []
    deletes = (body.get("deletes") or {}).get("tuple_keys") or []
    model = body["authorization_model_id"]
    found = []
    for chunk in _chunks(writes):
        found.append({"authorization_model_id": model, "writes": {"tuple_keys": chunk}})
    for chunk in _chunks(deletes):
        found.append({"authorization_model_id": model, "deletes": {"tuple_keys": chunk}})
    return found


def _key(item: tuple[str, str, str]) -> dict:
    user, relation, obj = item
    return {"user": user, "relation": relation, "object": obj}
