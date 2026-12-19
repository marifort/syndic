"""Join the gateway identity, the Vault roles, the rules, and the tuples.

The file pass reads the published rules and, unless the config says the store
is the directory, the tuple file. The live pass runs when this process is the
gateway: it fetches the workload JWT, mints each role, runs that role's query,
revokes the role, and reads the OpenFGA store. Pass --config or CHECK_CONFIG
to name SPIRE, Vault, the ledger, OpenFGA, the closed corpora, and the payroll memo. Omitted
fields keep the lab. A missing name is a refusal. A row that cannot match, or
a reason no fixture produces, is a warning.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from urllib import error, request

from gateway.authz_data import EXPECT, load_tuples
from gateway.connectors import all_connectors, id_query
from gateway.failclosed import FGA_DOWN, VAULT_DOWN, check_line, refusal_reason
from gateway.fga import check
from gateway.fga_admin import FgaError, read_tuples
from gateway.rules import RuleLoadError, _row_exprs, read_rules
from gateway.spiffe import fetch_svid

FIXED_TOOLS = ("console", "search_policy", "record_invoice", "decision-log")
CANARY = "compensation figures"
BLOCKS = {
    "spire": {"socket", "trust_domain", "gateway_id", "audience"},
    "vault": {"addr", "login_role", "record_role", "record_probe"},
    "ledger": {"host", "port", "database", "person"},
    "openfga": {"url", "store_id", "model_id", "tuples", "expect"},
    "rules": {"closed", "tools", "canary"},
}
Finding = tuple[str, str]


class Periphery:
    """The external services this check talks to. Unset fields use the lab."""

    def __init__(self) -> None:
        trust = os.environ.get("TRUST_DOMAIN", "syndic.example")
        self.tuples_mode = "file"
        self.expectations = list(EXPECT)
        self.closed = ("payroll",)
        self.tools = _with_record_tools(FIXED_TOOLS)
        self.canary = _default_canary()
        self.vault_addr = os.environ.get("VAULT_ADDR", "")
        self.login_role = os.environ.get("VAULT_LOGIN_ROLE", "pay-gateway")
        self.record_role = os.environ.get("VAULT_RECORD_ROLE", "ap-invoice-record")
        self.record_probe = os.environ.get("RECORD_PROBE_SQL", "SELECT id FROM vendors LIMIT 1")
        self.trust_domain = trust
        self.gateway_id = os.environ.get("GATEWAY_SPIFFE_ID", f"spiffe://{trust}/workload/pay-gateway")
        self.audience = os.environ.get("VAULT_AUDIENCE", "vault.syndic.example")
        self.spire_socket = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")
        self.fga_url = os.environ.get("FGA_API_URL", "")
        self.fga_store = os.environ.get("FGA_STORE_ID", "")
        self.fga_model = os.environ.get("FGA_MODEL_ID", "")
        self.pghost = os.environ.get("PGHOST", "postgres")
        self.pgport = int(os.environ.get("PGPORT", "5432"))
        self.pgdatabase = os.environ.get("PGDATABASE", "payables")
        self.person = os.environ.get("CHECK_PERSON", "alice")


def main() -> None:
    if not _run_here():
        _exec_in_gateway()
    try:
        cfg = load_periphery()
        rules = read_rules()
    except (RuleLoadError, ValueError) as exc:
        print(f"refuse: {exc}")
        raise SystemExit(1) from exc
    tuples = None
    if cfg.tuples_mode == "file":
        try:
            tuples = load_tuples()
        except (FileNotFoundError, ValueError) as exc:
            print(f"refuse: {exc}")
            raise SystemExit(1) from exc
    findings = file_findings(rules, tuples, cfg.closed, cfg.tools)
    findings.extend(canary_findings(rules, cfg.canary))
    notes, live = live_findings(rules, tuples, cfg)
    findings.extend(live)
    for note in notes:
        print(note)
    for level, message in findings:
        print(f"{level}: {message}")
    if any(level == "refuse" for level, _ in findings):
        print("check failed")
        raise SystemExit(1)
    print("check ok")


def _run_here() -> bool:
    socket = os.environ.get("SPIRE_SOCKET", "/opt/spire/sockets/agent/api.sock")
    return _yaml_available() and Path(socket).exists()


def _yaml_available() -> bool:
    try:
        import yaml  # noqa: F401
    except ModuleNotFoundError:
        return False
    return True


def _exec_in_gateway() -> None:
    args = sys.argv[1:]
    if args and args[0] == "check":
        args = args[1:]
    command = ["docker", "compose", "exec", "-T", "gateway", "python", "-m", "gateway", "check", *args]
    raise SystemExit(subprocess.call(command))


def _yaml():
    import yaml
    return yaml


def _config_path() -> Path | None:
    args = sys.argv[1:]
    if "--config" in args:
        index = args.index("--config")
        if index + 1 >= len(args):
            raise ValueError("check needs a path after --config")
        return Path(args[index + 1])
    env = os.environ.get("CHECK_CONFIG", "")
    return Path(env) if env else None


def _apply_block(cfg: Periphery, raw: dict, path: Path) -> None:
    spire = raw.get("spire") or {}
    vault = raw.get("vault") or {}
    ledger = raw.get("ledger") or {}
    fga = raw.get("openfga") or {}
    rules = raw.get("rules") or {}
    if "socket" in spire:
        cfg.spire_socket = str(spire["socket"])
    if "trust_domain" in spire:
        cfg.trust_domain = str(spire["trust_domain"])
    if "gateway_id" in spire:
        cfg.gateway_id = str(spire["gateway_id"])
    if "audience" in spire:
        cfg.audience = str(spire["audience"])
    if "addr" in vault:
        cfg.vault_addr = str(vault["addr"])
    if "login_role" in vault:
        cfg.login_role = str(vault["login_role"])
    if "record_role" in vault:
        cfg.record_role = str(vault["record_role"])
    if "record_probe" in vault:
        cfg.record_probe = str(vault["record_probe"])
    if "host" in ledger:
        cfg.pghost = str(ledger["host"])
    if "port" in ledger:
        try:
            cfg.pgport = int(ledger["port"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{path.name} ledger port is a whole number") from exc
    if "database" in ledger:
        cfg.pgdatabase = str(ledger["database"])
    if "person" in ledger and str(ledger["person"]).strip():
        cfg.person = str(ledger["person"]).strip()
    if "url" in fga:
        cfg.fga_url = str(fga["url"])
    if "store_id" in fga:
        cfg.fga_store = str(fga["store_id"])
    if "model_id" in fga:
        cfg.fga_model = str(fga["model_id"])
    if "tuples" in fga:
        mode = str(fga["tuples"])
        if mode not in {"file", "store"}:
            raise ValueError(f"{path.name} openfga tuples is file or store")
        cfg.tuples_mode = mode
    if "expect" in fga:
        cfg.expectations = _load_expect(fga["expect"], path)
    if "closed" in rules:
        cfg.closed = _names(rules["closed"], path, "closed")
    if "tools" in rules:
        cfg.tools = _names(rules["tools"], path, "tools")
    if "canary" in rules:
        cfg.canary = _canary_path(rules["canary"], path)


def _default_canary() -> Path:
    override = os.environ.get("PAYROLL_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "corpus" / "payroll" / "staff-pay.md"


def _canary_path(value: object, path: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path.name} rules canary is a path")
    source = Path(value.strip())
    if not source.is_absolute():
        source = path.parent / source
    return source


def canary_findings(rules: dict[str, dict], memo: Path) -> list[Finding]:
    """The same two refusals publish uses. A missing memo is skipped."""
    if not memo.is_file():
        return []
    text = memo.read_text()
    if CANARY not in text:
        return [("refuse", "payroll canary missing")]
    found: list[Finding] = []
    for rule in rules.values():
        name = str(rule.get("id") or rule.get("tool") or "")
        cite = str(rule.get("cite") or "")
        decline = str(rule.get("decline") or "")
        if CANARY in cite or CANARY in decline:
            found.append(("refuse", f"{name} contains the payroll canary"))
    return found


def _names(value: object, path: Path, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"{path.name} rules {field} is a list of names")
    return tuple(item.strip() for item in value)


def _load_expect(value: object, path: Path) -> list[tuple[str, str, str, bool]]:
    if value == "none":
        return []
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path.name} openfga expect is a path or none")
    source = Path(value)
    if not source.is_absolute():
        source = path.parent / source
    if not source.is_file():
        raise ValueError(f"no assertions at {source}")
    raw = _yaml().safe_load(source.read_text())
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{source.name} is not an assertion list")
    found: list[tuple[str, str, str, bool]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError(f"{source.name} has an assertion that is not a record")
        user = str(item.get("user") or "")
        relation = str(item.get("relation") or "")
        obj = str(item.get("object") or "")
        allow = item.get("allow")
        if not user or not relation or not obj or not isinstance(allow, bool):
            raise ValueError(f"{source.name} assertion needs user, relation, object, and allow")
        found.append((user, relation, obj, allow))
    return found


def load_periphery() -> Periphery:
    cfg = Periphery()
    path = _config_path()
    if path is None:
        return cfg
    if not path.is_file():
        raise ValueError(f"no check config at {path}")
    raw = _yaml().safe_load(path.read_text())
    if not isinstance(raw, dict):
        raise ValueError(f"{path.name} is not a check config")
    unknown = sorted(set(raw) - set(BLOCKS))
    if unknown:
        raise ValueError(f"{path.name} has unknown field {unknown[0]}")
    for block, allowed in BLOCKS.items():
        body = raw.get(block)
        if body is None:
            continue
        if not isinstance(body, dict):
            raise ValueError(f"{path.name} {block} is not a record")
        extra = sorted(set(body) - allowed)
        if extra:
            raise ValueError(f"{path.name} {block} has unknown field {extra[0]}")
    _apply_block(cfg, raw, path)
    return cfg


def file_findings(
    rules: dict[str, dict],
    tuples: list[tuple[str, str, str]] | None,
    closed: tuple[str, ...] = ("payroll",),
    tools: tuple[str, ...] = FIXED_TOOLS,
) -> list[Finding]:
    found: list[Finding] = []
    for rule in rules.values():
        corpus = str(rule.get("corpus") or "")
        name = str(rule.get("id") or rule.get("tool") or "")
        if corpus in closed:
            found.append(("refuse", f"{name} names corpus {corpus}, and that corpus stays closed"))
        found.extend(_word_warnings(rule, name))
        found.extend(_reason_warnings(rule, name))
        found.extend(_row_warnings(rule, name))
    if tuples is not None:
        found.extend(_relation_findings(rules, tuples, closed, tools))
    return found


def acceptance_line(role: str, person: str) -> str:
    return f"minted {role} and revoked, query ran, stamped {person}, absent from pg_roles"


def issuer_findings() -> list[Finding]:
    issuer = os.environ.get("IDP_ISSUER", "").strip()
    secret = os.environ.get("IDP_JWT_SECRET", "")
    if issuer and secret:
        return [("refuse", "IDP_JWT_SECRET is set beside an issuer. HMAC is the lab path.")]
    return []


def live_findings(
    rules: dict[str, dict],
    tuples: list[tuple[str, str, str]] | None,
    cfg: Periphery,
) -> tuple[list[str], list[Finding]]:
    notes, vault = _live_vault(rules, cfg)
    return notes, issuer_findings() + _live_openfga(rules, tuples, cfg) + vault


def _relation_findings(
    rules: dict[str, dict],
    tuples: list[tuple[str, str, str]],
    closed: tuple[str, ...],
    tools: tuple[str, ...],
) -> list[Finding]:
    found: list[Finding] = []
    named = {str(rule.get("tool") or "") for rule in rules.values()}
    named.update(tools)
    named.discard("")
    for tool in sorted(named):
        if not _related(tuples, "executor", f"tool:{tool}"):
            found.append(("refuse", f"tool {tool} has no executor tuple"))
        if not _related(tuples, "allowed_group", f"tool:{tool}"):
            found.append(("refuse", f"tool {tool} has no allowed_group tuple"))
    seen: set[str] = set()
    for rule in rules.values():
        corpus = str(rule.get("corpus") or "")
        if not corpus or corpus in closed or corpus in seen:
            continue
        seen.add(corpus)
        if not _related(tuples, "reader_group", f"corpus:{corpus}"):
            found.append(("refuse", f"corpus {corpus} has no reader_group tuple"))
        if not _related(tuples, "reader_agent", f"corpus:{corpus}"):
            found.append(("refuse", f"corpus {corpus} has no reader_agent tuple"))
    for corpus in closed:
        if _related(tuples, "reader_group", f"corpus:{corpus}") or _related(tuples, "reader_agent", f"corpus:{corpus}"):
            found.append(("refuse", f"corpus {corpus} has a reader, and that corpus stays closed"))
    return found


def _live_openfga(
    rules: dict[str, dict],
    tuples: list[tuple[str, str, str]] | None,
    cfg: Periphery,
) -> list[Finding]:
    if cfg.fga_url:
        os.environ["FGA_API_URL"] = cfg.fga_url
    os.environ["FGA_STORE_ID"] = cfg.fga_store
    os.environ["FGA_MODEL_ID"] = cfg.fga_model
    if not cfg.fga_store or not cfg.fga_model or cfg.fga_store == "pending":
        if cfg.tuples_mode == "store":
            return [("refuse", "OpenFGA is not configured. The store was not checked.")]
        return [("warn", "OpenFGA is not configured. The store was not checked.")]
    try:
        live = set(read_tuples(cfg.fga_store))
    except FgaError as exc:
        if str(exc) == FGA_DOWN or refusal_reason(exc) == FGA_DOWN:
            return [("refuse", check_line(FGA_DOWN))]
        return [("refuse", str(exc))]
    found: list[Finding] = []
    if cfg.tuples_mode == "store":
        found.extend(_relation_findings(rules, sorted(live), cfg.closed, cfg.tools))
    else:
        file_tuples = set(tuples or [])
        for item in sorted(file_tuples - live):
            found.append(("refuse", f"policy/tuples.yaml has {' '.join(item)} and the store does not"))
        for item in sorted(live - file_tuples):
            found.append(("warn", f"the store has {' '.join(item)} and policy/tuples.yaml does not"))
        for corpus in cfg.closed:
            for user, relation, obj in sorted(live):
                if obj == f"corpus:{corpus}" and relation in {"reader_group", "reader_agent"}:
                    found.append(("refuse", f"the store lets {user} read corpus {corpus}"))
    for user, relation, obj, expected in cfg.expectations:
        allowed, err = check(user, relation, obj)
        if err == FGA_DOWN or (err and refusal_reason(RuntimeError(err)) == FGA_DOWN):
            found.append(("refuse", check_line(FGA_DOWN)))
            return found
        if err:
            found.append(("refuse", f"{user} {relation} {obj}: {err}"))
            continue
        if bool(allowed) is not expected:
            found.append(("refuse", f"{user} {relation} {obj} -> {allowed}, expected {expected}"))
    return found


def _live_vault(rules: dict[str, dict], cfg: Periphery) -> tuple[list[str], list[Finding]]:
    if not cfg.vault_addr:
        return [], [("warn", "Vault is not configured. The roles were not minted.")]
    try:
        issued, svid = fetch_svid(cfg.audience, cfg.spire_socket)
    except RuntimeError as exc:
        return [], [("refuse", f"SPIRE did not issue a workload JWT: {exc}")]
    if issued != cfg.gateway_id:
        return [], [("refuse", f"SPIRE issued {issued}. The gateway identity is {cfg.gateway_id}")]
    try:
        token = _vault_login(svid, cfg.vault_addr, cfg.login_role)
    except RuntimeError as exc:
        if str(exc) == VAULT_DOWN:
            return [], [("refuse", check_line(VAULT_DOWN))]
        return [], [("refuse", str(exc))]
    notes: list[str] = []
    found: list[Finding] = []
    probed: set[str] = set()
    ledger = (cfg.pghost, cfg.pgport, cfg.pgdatabase)
    for rule in rules.values():
        connector = all_connectors().get(str(rule.get("record") or ""))
        if connector is None or connector.vault_role in probed:
            continue
        probed.add(connector.vault_role)
        _mint(
            token, connector.vault_role, id_query(connector), (0,),
            f"cannot run the {connector.name} query", notes, found, cfg.vault_addr, ledger,
            cfg.person, set(connector.fields),
        )
    from gateway.record import role_for
    for connector in all_connectors().values():
        write = connector.write
        if write is None:
            continue
        role = role_for(write)
        if role in probed:
            continue
        probed.add(role)
        probe = cfg.record_probe if role == cfg.record_role else write.probe
        _mint(
            token, role, probe, (),
            "cannot run the record lookup", notes, found, cfg.vault_addr, ledger,
            cfg.person,
        )
    if cfg.record_role not in probed:
        _mint(
            token, cfg.record_role, cfg.record_probe, (),
            "cannot run the record lookup", notes, found, cfg.vault_addr, ledger,
            cfg.person,
        )
    return notes, found


def _with_record_tools(tools: tuple[str, ...]) -> tuple[str, ...]:
    names = list(tools)
    for connector in all_connectors().values():
        write = connector.write
        if write is not None and write.tool not in names:
            names.append(write.tool)
    return tuple(names)


def _mint(
    token: str, role: str, sql: str, params: tuple, label: str,
    notes: list[str], found: list[Finding], addr: str, ledger: tuple[str, int, str],
    person: str, columns: set[str] | None = None,
) -> None:
    lease = ""
    username = ""
    ok = False
    try:
        username, _password, lease = _vault_creds(token, role, addr)
        names, stamped = _probe(username, _password, sql, params, ledger, person)
        if columns is not None and set(names) != columns:
            raise RuntimeError(
                f"the {role} query returned {', '.join(names) or 'no columns'}. "
                f"The connector lists {', '.join(sorted(columns))}"
            )
        if stamped != person:
            raise RuntimeError(f"session was stamped {stamped or 'empty'}. The person is {person}")
        ok = True
    except RuntimeError as exc:
        if str(exc) == VAULT_DOWN:
            found.append(("refuse", check_line(VAULT_DOWN)))
        else:
            text = str(exc)
            found.append(("refuse", text if role in text else f"Vault role {role} {label}: {text}"))
    if not lease:
        return
    try:
        _vault_revoke(token, lease, addr)
    except RuntimeError as exc:
        if str(exc) == VAULT_DOWN:
            found.append(("refuse", check_line(VAULT_DOWN)))
        else:
            found.append(("refuse", f"Vault role {role} was minted and the revoke failed: {exc}"))
        return
    if not username:
        return
    try:
        witness, witness_password, witness_lease = _vault_creds(token, role, addr)
    except RuntimeError as exc:
        if str(exc) == VAULT_DOWN:
            found.append(("refuse", check_line(VAULT_DOWN)))
        else:
            found.append(("refuse", f"Vault role {role} cannot confirm pg_roles: {exc}"))
        return
    try:
        present = _rolename_present(witness, witness_password, ledger, username)
    except RuntimeError as exc:
        found.append(("refuse", f"Vault role {role} cannot read pg_roles: {exc}"))
        present = True
    try:
        _vault_revoke(token, witness_lease, addr)
    except RuntimeError as exc:
        if str(exc) == VAULT_DOWN:
            found.append(("refuse", check_line(VAULT_DOWN)))
        else:
            found.append(("refuse", f"Vault role {role} was minted and the revoke failed: {exc}"))
        return
    if present:
        found.append(("refuse", f"Vault role {role} is still in pg_roles after revoke"))
        return
    if ok:
        notes.append(acceptance_line(role, person))


def _word_warnings(rule: dict, name: str) -> list[Finding]:
    answers = {str(term).strip().lower() for term in rule.get("answer_when_query_has") or [] if str(term).strip()}
    declines = {str(term).strip().lower() for term in rule.get("decline_when_query_has") or [] if str(term).strip()}
    return [
        ("warn", f"{name} word {word!r} is an answer word and a decline word")
        for word in sorted(answers & declines)
    ]


def _reason_warnings(rule: dict, name: str) -> list[Finding]:
    used: set[str] = set()
    for fixture in rule.get("fixtures") or []:
        reasons = fixture.get("reasons") or []
        if isinstance(reasons, str):
            reasons = [reasons]
        used.update(str(reason) for reason in reasons)
    declared: list[str] = []
    if str(rule.get("hit") or "all") == "all":
        declared = [str(condition.get("reason") or "").strip() for condition in rule.get("when_all") or []]
    else:
        for item in rule.get("table") or []:
            if not item.get("payable"):
                declared.append(str(item.get("reason") or "").strip())
    return [
        ("warn", f"{name} reason {reason!r} is not produced by any fixture")
        for reason in declared
        if reason and reason not in used
    ]


def _row_warnings(rule: dict, name: str) -> list[Finding]:
    hit = str(rule.get("hit") or "all")
    table = rule.get("table") or []
    if hit == "all" or not isinstance(table, list):
        return []
    found: list[Finding] = []
    earlier: list[tuple[int, set[str]]] = []
    for index, item in enumerate(table, start=1):
        exprs = {part.strip() for part in _row_exprs(item) if part.strip()}
        for previous, prior in earlier:
            if exprs == prior:
                found.append(("warn", f"{name} row {index} has the same expressions as row {previous}"))
                break
            if hit == "first" and prior <= exprs:
                found.append(("warn", f"{name} row {index} cannot match under hit first. Row {previous} is the same check or a wider one"))
                break
        earlier.append((index, exprs))
    return found


def _related(tuples: list[tuple[str, str, str]], relation: str, obj: str) -> bool:
    return any(item[1] == relation and item[2] == obj for item in tuples)


def _vault_login(svid: str, addr: str, role: str) -> str:
    body = json.dumps({"role": role, "jwt": svid}).encode()
    req = request.Request(f"{addr.rstrip('/')}/v1/auth/jwt/login", data=body, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=5) as resp:
            doc = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        if exc.code in {502, 503, 504}:
            raise RuntimeError(VAULT_DOWN) from exc
        detail = exc.read().decode(errors="replace")[:240]
        raise RuntimeError(f"Vault login failed: {detail}") from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(VAULT_DOWN) from exc
    return str(doc["auth"]["client_token"])


def _vault_creds(token: str, role: str, addr: str) -> tuple[str, str, str]:
    req = request.Request(f"{addr.rstrip('/')}/v1/database/creds/{role}", headers={"X-Vault-Token": token})
    try:
        with request.urlopen(req, timeout=8) as resp:
            doc = json.loads(resp.read().decode())
    except error.HTTPError as exc:
        if exc.code in {502, 503, 504}:
            raise RuntimeError(VAULT_DOWN) from exc
        detail = exc.read().decode(errors="replace")[:240]
        raise RuntimeError(f"Vault role {role} cannot be minted: {detail}") from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(VAULT_DOWN) from exc
    return str(doc["data"]["username"]), str(doc["data"]["password"]), str(doc["lease_id"])


def _vault_revoke(token: str, lease_id: str, addr: str) -> None:
    body = json.dumps({"lease_id": lease_id}).encode()
    req = request.Request(
        f"{addr.rstrip('/')}/v1/sys/leases/revoke", data=body,
        headers={"X-Vault-Token": token, "Content-Type": "application/json"}, method="PUT",
    )
    try:
        with request.urlopen(req, timeout=8) as resp:
            resp.read()
    except error.HTTPError as exc:
        if exc.code in {502, 503, 504}:
            raise RuntimeError(VAULT_DOWN) from exc
        detail = exc.read().decode(errors="replace")[:240]
        raise RuntimeError(detail) from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(VAULT_DOWN) from exc


def _probe(
    username: str, password: str, sql: str, params: tuple, ledger: tuple[str, int, str], person: str,
) -> tuple[list[str], str]:
    import psycopg

    host, port, database = ledger
    try:
        with psycopg.connect(
            host=host, port=port, dbname=database, user=username, password=password,
            connect_timeout=5, options="-c statement_timeout=3000",
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT set_config('application_name', %s, false)", (person,))
                seen = cur.fetchone()
                stamped = "" if seen is None else str(seen[0])
                cur.execute(sql, params)
                cur.fetchone()
                return [desc.name for desc in cur.description or []], stamped
    except Exception as exc:
        raise RuntimeError(str(exc).splitlines()[0][:240]) from exc


def _rolename_present(username: str, password: str, ledger: tuple[str, int, str], rolname: str) -> bool:
    import psycopg

    host, port, database = ledger
    try:
        with psycopg.connect(
            host=host, port=port, dbname=database, user=username, password=password,
            connect_timeout=5, options="-c statement_timeout=3000",
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT rolname FROM pg_roles WHERE rolname = %s", (rolname,))
                return cur.fetchone() is not None
    except Exception as exc:
        raise RuntimeError(str(exc).splitlines()[0][:240]) from exc


if __name__ == "__main__":
    main()
