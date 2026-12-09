"""Write the OpenFGA store, model, and tuples, then fail if a check is wrong."""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib import error, request

from gateway.authz_data import EXPECT, load_tuples

ROOT = Path(__file__).resolve().parents[1]
API = os.environ.get("FGA_API_URL", "http://127.0.0.1:8090").rstrip("/")


def call(method: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    req = request.Request(API + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode()
    except error.HTTPError as exc:
        raise SystemExit(f"{method} {path} failed: {exc.read().decode(errors='replace')}") from exc
    return json.loads(raw or "{}")


def main() -> None:
    model_path = Path(os.environ.get("FGA_MODEL_PATH", ROOT / "model" / "authorization-model.json"))
    env_path = Path(os.environ.get("FGA_ENV_FILE", ROOT / ".state" / "fga.env"))
    store = call("POST", "/stores", {"name": "syndic"})["id"]
    model_doc = json.loads(model_path.read_text())
    model = call("POST", f"/stores/{store}/authorization-models", model_doc)["authorization_model_id"]
    try:
        tuples = load_tuples()
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    keys = [{"user": user, "relation": relation, "object": obj} for user, relation, obj in tuples]
    for offset in range(0, len(keys), 80):
        call("POST", f"/stores/{store}/write", {
            "authorization_model_id": model,
            "writes": {"tuple_keys": keys[offset:offset + 80]},
        })
    failures = []
    for user, relation, obj, expected in EXPECT:
        allowed = call("POST", f"/stores/{store}/check", {
            "authorization_model_id": model,
            "tuple_key": {"user": user, "relation": relation, "object": obj},
        }).get("allowed")
        if bool(allowed) is not expected:
            failures.append(f"{user} {relation} {obj} -> {allowed}, expected {expected}")
    if failures:
        raise SystemExit("OpenFGA checks failed:\n" + "\n".join(failures))
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text(f"FGA_STORE_ID={store}\nFGA_MODEL_ID={model}\n")
    print(f"OpenFGA store {store} model {model}")


if __name__ == "__main__":
    main()
