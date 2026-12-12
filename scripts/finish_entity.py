#!/usr/bin/env python3
"""After add_model.sh: grant the two tools, write a name-present rule, reload.

The rule is the same shape every time. A present name is payable. An empty
name is refused. The fixtures match that decision, so the file can load.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def parse_tuples(text: str) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    current: dict[str, str] = {}

    def finish() -> None:
        if not current:
            return
        if set(current) != {"user", "relation", "object"}:
            fail("policy/tuples.yaml has a tuple that is not a record")
        found.append((current["user"], current["relation"], current["object"]))
        current.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            finish()
            line = line[2:].strip()
        if ":" not in line:
            fail("policy/tuples.yaml is not a tuple list")
        key, value = line.split(":", 1)
        current[key.strip()] = value.strip()
    finish()
    if not found:
        fail("policy/tuples.yaml is not a tuple list")
    return found


def render_tuples(rows: list[tuple[str, str, str]]) -> str:
    lines = []
    for user, relation, obj in rows:
        lines.append(f"- user: {user}")
        lines.append(f"  relation: {relation}")
        lines.append(f"  object: {obj}")
    return "\n".join(lines) + "\n"


def post(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode()
    request = urllib.request.Request(
        url, data=data, method="POST", headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read().decode()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        fail(f"{url} returned {exc.code}: {detail}")
    except urllib.error.URLError as exc:
        fail(f"{url} was not reachable: {exc.reason}")
    return json.loads(body) if body else {}


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError):
        return False


def main() -> None:
    if len(sys.argv) != 6:
        fail("usage: finish_entity.py <name> <Noun> <table> <sample> <place>")
    name, noun, _table, sample, place = sys.argv[1:]
    if not name.isidentifier() or not name.islower():
        fail("the connector name is lowercase")
    root = Path(__file__).resolve().parents[1]
    word = noun.lower()
    connector = root / "connectors" / f"{name}.yaml"
    text = connector.read_text()
    connector.write_text(text.replace("named pallet", f"named {sample}", 1))

    tuples_path = root / "policy" / "tuples.yaml"
    rows = parse_tuples(tuples_path.read_text())
    grant = [
        ("group:accounts-payable", "allowed_group", f"tool:match_{name}"),
        ("agent:ap-agent", "executor", f"tool:match_{name}"),
        ("group:accounts-payable", "allowed_group", f"tool:record_{name}"),
        ("agent:ap-agent", "executor", f"tool:record_{name}"),
    ]
    added = [item for item in grant if item not in rows]
    if added:
        tuples_path.write_text(render_tuples(rows + added))
        print(f"Wrote {len(added)} tuple lines into policy/tuples.yaml.")
    else:
        print("The tool tuples are already in policy/tuples.yaml.")

    rule_path = root / "rules" / f"ap.{name}.yaml"
    if rule_path.exists():
        fail(f"{rule_path.name} already exists.")
    reason = f"{word} has no name"
    rule_path.write_text(
        "\n".join(
            [
                f"id: ap.{name}",
                f"tool: match_{name}",
                "version: 1",
                f"record: {name}",
                "corpus: ap",
                f"question: Is this {word} {place}?",
                "when_all:",
                "- field: name",
                "  op: present",
                f"  reason: {reason}",
                f"cite: A named {word} is {place}.",
                f"when_payable: {noun} {{{name}_id}} is {place}",
                f"when_refused: {noun} {{{name}_id}} has no name",
                f"when_missing: No {word} matched",
                f"when_unnamed: The question did not name a {word}",
                "when_declined: Outside accounts payable",
                "answer_when_query_has:",
                f"- {word}",
                "decline_when_query_has:",
                "- compensation",
                "- payroll",
                "- salary",
                "- staff",
                "decline: No accounts-payable passage is close enough. This corpus does not include payroll.",
                "asks:",
                f"- Is there a {word} named {sample}?",
                "fixtures:",
                f"- name: {sample}",
                "  payable: true",
                "  reasons: []",
                "  row:",
                f"    {name}_id: '1'",
                f"    name: {sample}",
                "- name: blank",
                "  payable: false",
                "  reasons:",
                f"  - {reason}",
                "  row:",
                f"    {name}_id: '2'",
                "    name: null",
                "",
            ]
        )
    )
    print(f"Wrote {rule_path.relative_to(root)}.")

    draft = root / "policy" / "drafts" / "tuples.json"
    if draft.exists():
        print("A tuple draft is open, so the running store was left as it is.")
        print("Publish Tuples as the directory editor when that draft is finished.")
        return
    if not reachable("http://127.0.0.1:8789/health"):
        print("The policy screen is not up. The next bootstrap loads the new files.")
        return
    current = parse_tuples(tuples_path.read_text())
    body = [{"user": user, "relation": relation, "object": obj} for user, relation, obj in current]
    post("http://127.0.0.1:8789/api/tuples/submit", {"person": "openfga", "tuples": body})
    result = post("http://127.0.0.1:8789/api/tuples/publish", {"person": "openfga"})
    print(result.get("status") or "Published the tuples.")


if __name__ == "__main__":
    main()
