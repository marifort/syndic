#!/usr/bin/env python3
"""Policy screen.

The controller drafts a rule. The auditor publishes it, and the running
gateway reloads that file when the fixtures pass. The directory editor drafts
tuples and publishes them into the current OpenFGA store. That same person
writes the model file. It does not change the model id the gateway is using.
"""
from __future__ import annotations

import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request

from gateway.authz_data import EXPECT, RELATIONS, load_tuples, load_users
from gateway.connectors import (
    ConnectorError,
    connector_documents,
    connectors_dir,
    dump_connector,
    parse_connector,
)
from gateway.fga_admin import FgaError
from gateway.history import archive
from gateway.policy import (
    check_proposed_model,
    check_rule,
    clear_rule_draft,
    draft_tuples,
    list_published_rules,
    list_rule_drafts,
    live_tuple_drift,
    normalize_rule,
    read_file_model,
    read_proposed_model,
    restore_rule_file,
    rule_draft,
    running_model,
    save_proposed_model,
    save_rule_draft,
    draft_users,
    publish_user_directory,
    save_tuple_draft,
    save_user_draft,
    set_rule_status,
    set_tuple_status,
    set_user_status,
    stage_proposed_model,
    tuple_draft,
    user_draft,
    write_published_rule,
    publish_tuples,
)
from gateway.rules import HITS, OPS

WEB_ROOT = Path(os.environ.get("WEB_ROOT", "/opt/app/web/publish"))
GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:9090").rstrip("/")
WEB = os.environ.get("WEB_URL", "http://web:8787").rstrip("/")

RULE_AUTHORS = {"controller"}
ACCESS = {"auditor"}
DIRECTORY = {"openfga"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} {fmt % args}", flush=True)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._json(200, {"status": "ok"})
            return
        if path == "/api/state":
            try:
                self._json(200, state())
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})
            return
        self._file(path)

    def do_POST(self) -> None:  # noqa: N802
        payload, err = self._body()
        if err or payload is None:
            self._json(400, {"error": err or "body is not json"})
            return
        person = str(payload.get("person") or "")
        routes = {
            "/api/rules/save": lambda: save_rule(person, payload, "draft"),
            "/api/rules/submit": lambda: save_rule(person, payload, "pending_review"),
            "/api/rules/reject": lambda: reject_rule(person, str(payload.get("id") or "")),
            "/api/rules/publish": lambda: publish_rule(person, str(payload.get("id") or "")),
            "/api/tuples/save": lambda: save_tuples_draft(person, payload, "draft"),
            "/api/tuples/submit": lambda: save_tuples_draft(person, payload, "pending_review"),
            "/api/tuples/reject": lambda: reject_tuples(person),
            "/api/tuples/publish": lambda: publish_tuple_draft(person),
            "/api/users/save": lambda: save_users_draft(person, payload, "draft"),
            "/api/users/submit": lambda: save_users_draft(person, payload, "pending_review"),
            "/api/users/reject": lambda: reject_users(person),
            "/api/users/publish": lambda: publish_user_draft(person),
            "/api/connectors/save": lambda: save_connector(person, payload.get("connector")),
            "/api/model/save": lambda: save_model(person, payload.get("model")),
            "/api/model/check": lambda: check_model(person),
            "/api/model/stage": lambda: stage_model(person),
        }
        action = routes.get(self.path)
        if action is None:
            self._json(404, {"error": "not found"})
            return
        try:
            status, body = action()
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
            return
        except FgaError as exc:
            self._json(400, {"error": str(exc)})
            return
        except Exception as exc:  # noqa: BLE001
            self._json(500, {"error": str(exc)})
            return
        self._json(status, body)

    def _file(self, path: str) -> None:
        name = "index.html" if path in {"", "/"} else path.lstrip("/")
        kind = {
            "index.html": "text/html; charset=utf-8",
            "app.js": "text/javascript; charset=utf-8",
            "connector-form.js": "text/javascript; charset=utf-8",
            "styles.css": "text/css; charset=utf-8",
            "marifort-company-badge.png": "image/png",
        }.get(name)
        if "/" in name or kind is None:
            self._json(404, {"error": "not found"})
            return
        target = WEB_ROOT / name
        raw = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> tuple[dict | None, str | None]:
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length).decode() or "{}")
        except json.JSONDecodeError:
            return None, "body is not json"
        if not isinstance(payload, dict):
            return None, "body is not a json object"
        return payload, None

    def _json(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def state() -> dict:
    try:
        tuples = [{"user": user, "relation": relation, "object": obj} for user, relation, obj in load_tuples()]
        tuple_error = ""
    except (FileNotFoundError, ValueError) as exc:
        tuples = []
        tuple_error = str(exc)
    running = running_model()
    return {
        "people": [
            {"id": "controller", "label": "controller · rules"},
            {"id": "openfga", "label": "openfga · directory"},
            {"id": "auditor", "label": "auditor · decisions"},
        ],
        "connectors": [
            {"name": str(item.get("name") or ""), "fields": _field_names(item)}
            for item in connector_documents()
        ],
        "connector_files": connector_documents(),
        "connector_schema": _connector_schema(),
        "ops": list(OPS),
        "hits": list(HITS),
        "relations": [
            {"name": name, "subject": subject, "object": obj}
            for name, (subject, obj) in RELATIONS.items()
        ],
        "rules": list_published_rules(),
        "drafts": list_rule_drafts(),
        "tuples": tuples,
        "tuple_error": tuple_error,
        "tuple_draft": tuple_draft(),
        "tuple_drift": live_tuple_drift(),
        "users": _published_users(),
        "user_error": _user_error(),
        "user_draft": user_draft(),
        "expectations": [f"{user} {relation} {obj} {'allow' if expected else 'deny'}" for user, relation, obj, expected in EXPECT],
        "model": {
            "running_id": running["id"],
            "running_error": running["error"],
            "file": read_file_model(),
            "proposed": read_proposed_model(),
        },
    }


def save_rule(person: str, payload: dict, status: str) -> tuple[int, dict]:
    if person not in RULE_AUTHORS:
        return 400, {"error": "The controller drafts a rule. The auditor publishes it."}
    document = save_rule_draft(person, payload.get("rule") or {}, status)
    word = "Submitted for review." if status == "pending_review" else "Draft saved. It is not the rule the gateway is running."
    return 200, {"status": word, "draft": document}


def reject_rule(person: str, rule_id: str) -> tuple[int, dict]:
    if person not in ACCESS:
        return 400, {"error": "The auditor sends a rule back."}
    if rule_draft(rule_id) is None:
        return 400, {"error": "there is no draft of that rule"}
    set_rule_status(rule_id, "draft")
    return 200, {"status": "Sent back to the controller. The published file is unchanged."}


def publish_rule(person: str, rule_id: str) -> tuple[int, dict]:
    if person not in ACCESS:
        return 400, {"error": "The auditor publishes a rule."}
    document = rule_draft(rule_id)
    if document is None:
        return 400, {"error": "there is no draft of that rule"}
    if document.get("status") != "pending_review":
        return 400, {"error": "Submit the rule for review before publishing it."}
    rule = normalize_rule(document["rule"])
    problem = check_rule(rule)
    if problem:
        return 400, {"error": problem}
    path, previous = write_published_rule(rule)
    gateway_error = _reload(f"{GATEWAY}/rules/reload")
    if gateway_error:
        restore_rule_file(path, previous)
        _reload(f"{GATEWAY}/rules/reload")
        return 400, {"error": f"The gateway kept the previous rules. {gateway_error}"}
    web_error = _reload(f"{WEB}/api/rules/reload")
    kept = archive("rules", rule["id"], previous, path.read_text(), ".yaml")
    clear_rule_draft(rule["id"])
    message = f"Published {rule['id']} version {rule['version']}. The running gateway is using it."
    if kept:
        message += " The previous copy is in history/."
    if web_error:
        message += f" The ask screen did not reload: {web_error}"
    return 200, {"status": message}


def save_tuples_draft(person: str, payload: dict, status: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor drafts tuples."}
    document = save_tuple_draft(person, payload.get("tuples") or [], status)
    word = "Submitted for review. The live store is unchanged." if status == "pending_review" else "Draft saved. The live store is unchanged."
    return 200, {"status": word, "draft": document}


def reject_tuples(person: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor sends tuples back."}
    if tuple_draft() is None:
        return 400, {"error": "there is no tuple draft"}
    set_tuple_status("draft")
    return 200, {"status": "Sent back. The live store is unchanged."}


def publish_tuple_draft(person: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor publishes tuples."}
    document = tuple_draft()
    if document is None:
        return 400, {"error": "there is no tuple draft"}
    if document.get("status") != "pending_review":
        return 400, {"error": "Submit the tuples for review before publishing them."}
    problem = publish_tuples(draft_tuples(document))
    if problem:
        return 400, {"error": problem}
    return 200, {"status": _published_access("The next check uses them.")}


def save_users_draft(person: str, payload: dict, status: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor adds a user."}
    document = save_user_draft(person, payload.get("users") or [], status)
    word = "Submitted for review. The ask screen is unchanged." if status == "pending_review" else "Draft saved. The ask screen is unchanged."
    return 200, {"status": word, "draft": document}


def reject_users(person: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor sends users back."}
    if user_draft() is None:
        return 400, {"error": "there is no user draft"}
    set_user_status("draft")
    return 200, {"status": "Sent back. The ask screen is unchanged."}


def publish_user_draft(person: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor publishes users."}
    document = user_draft()
    if document is None:
        return 400, {"error": "there is no user draft"}
    if document.get("status") != "pending_review":
        return 400, {"error": "Submit the users for review before publishing them."}
    problem = publish_user_directory(draft_users(document))
    if problem:
        return 400, {"error": problem}
    return 200, {"status": _published_access("The ask screen lists them after a refresh.")}


def _published_access(tail: str) -> str:
    message = f"Published to the current OpenFGA store, policy/tuples.yaml, and policy/users.yaml. {tail} A file that changed keeps its previous copy in history/."
    web_error = _reload(f"{WEB}/api/people/reload")
    if web_error:
        message += f" The ask screen did not reload: {web_error}"
    return message


def _published_users() -> list[dict[str, str]]:
    try:
        return [{"id": user_id, "group": group} for user_id, group in load_users()]
    except (FileNotFoundError, ValueError):
        return []


def _user_error() -> str:
    try:
        load_users()
    except (FileNotFoundError, ValueError) as exc:
        return str(exc)
    return ""


def save_connector(person: str, raw: object) -> tuple[int, dict]:
    if person not in RULE_AUTHORS:
        return 400, {"error": "The controller saves a connector."}
    if not isinstance(raw, dict):
        return 400, {"error": "connector is a record"}
    prepared = _prepare_connector(raw)
    name = str(prepared.get("name") or "")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        return 400, {"error": "the connector name is a short lowercase word"}
    filename = f"{name}.yaml"
    try:
        parse_connector(prepared, filename)
        text = dump_connector(prepared)
        import yaml
        loaded = yaml.safe_load(text)
        parse_connector(loaded, filename)
    except ConnectorError as exc:
        return 400, {"error": str(exc)}
    path = connectors_dir() / filename
    previous = path.read_text() if path.is_file() else None
    archive("connectors", name, previous, text, ".yaml")
    path.write_text(text)
    gateway_error = _reload(f"{GATEWAY}/connectors/reload")
    web_error = _reload(f"{WEB}/api/connectors/reload")
    message = f"Saved connectors/{filename}."
    if gateway_error:
        message += f" The gateway did not reload: {gateway_error}"
    if web_error:
        message += f" The record screen did not reload: {web_error}"
    else:
        message += " The gateway reloaded the file. The table and the Vault role still have to exist before a question can read it."
    return 200, {"status": message, "connector": loaded}


def _prepare_connector(raw: dict) -> dict:
    prepared = dict(raw)
    write = prepared.get("write")
    if not isinstance(write, dict) or not str(write.get("tool") or "").strip():
        prepared.pop("write", None)
    return prepared


def _field_names(raw: dict) -> list[str]:
    names = []
    for item in raw.get("fields") or []:
        if isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]))
        elif isinstance(item, str):
            names.append(item)
    return names


def _connector_schema() -> dict:
    path = connectors_dir() / "connector.schema.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text())


def save_model(person: str, raw: object) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor edits the model."}
    if not isinstance(raw, dict):
        return 400, {"error": "the model is not a JSON object"}
    document = save_proposed_model(raw)
    return 200, {"status": "Saved as model/proposed.json. The running gateway still uses its current model id.", "model": document}


def check_model(person: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor checks the model."}
    problem = check_proposed_model()
    if problem:
        return 400, {"error": problem}
    return 200, {"status": "The assertions passed on a store the gateway is not using. The running model id is unchanged."}


def stage_model(person: str) -> tuple[int, dict]:
    if person not in DIRECTORY:
        return 400, {"error": "The directory editor stages the model."}
    problem = stage_proposed_model()
    if problem:
        return 400, {"error": problem}
    return 200, {"status": "Written to model/authorization-model.json for the next install. The running gateway still uses its current model id. A file that changed keeps its previous copy in history/."}


def _reload(url: str) -> str | None:
    req = request.Request(url, data=b"{}", method="POST", headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode() or "{}")
    except error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        return detail or f"HTTP {exc.code}"
    except error.URLError as exc:
        return f"not reachable: {exc.reason}"
    if isinstance(body, dict) and body.get("error"):
        return str(body["error"])
    return None


def main() -> None:
    print("syndic policy on :8789", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8789), Handler).serve_forever()


if __name__ == "__main__":
    main()
