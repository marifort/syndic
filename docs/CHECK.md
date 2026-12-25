# The check

`python -m gateway check` asks whether the gateway's identity, the Vault roles, the published rules, and the OpenFGA tuples name the same program, the same tool, and the same read. It is an operator command on the gateway image. It is not a tool. A person asking a question cannot mint a database login by calling it.

The lab run looks like this:

```text
minted ap-invoice-match and revoked, query ran, stamped alice, absent from pg_roles
minted ap-product-match and revoked, query ran, stamped alice, absent from pg_roles
minted ap-receipt-match and revoked, query ran, stamped alice, absent from pg_roles
minted ap-vehicle-match and revoked, query ran, stamped alice, absent from pg_roles
minted ap-invoice-record and revoked, query ran, stamped alice, absent from pg_roles
minted ap-product-record and revoked, query ran, stamped alice, absent from pg_roles
minted ap-vehicle-record and revoked, query ran, stamped alice, absent from pg_roles
warn: ap.pay reason 'invoice has no purchase order' is not produced by any fixture
check ok
```

That list is this repository on 18 Dec 2026. Each published connector contributes its match role. Each connector that has a write contributes that role too. A tree without the product and vehicle rules prints the invoice and receipt lines only.

When Vault or OpenFGA does not answer, the line is a refusal and the command exits 1:

```text
refuse: Vault is unavailable. The call is refused. The refusal is written to the audit line.
check failed
```

The same sentence, with OpenFGA in place of Vault, is the refusal when OpenFGA does not answer. The gateway writes that refusal on the audit line of the question that was refused. `GET /health` stays up. It does not call either service.

`check ok` means nothing was refused. Warnings are printed and the command still exits 0. `check failed` means at least one line begins with `refuse:`, and the command exits 1. A refusal does not change the published rules, the tuple file, or the OpenFGA store.

## Where it runs

The command has to be the gateway workload. SPIRE names that process `pay-gateway`, and Vault logs in only that SPIFFE ID. In the lab that process is the gateway container, uid 1003.

From the project directory, either of these runs it there:

```bash
python -m gateway check
docker compose exec -T gateway python -m gateway check
```

The host virtualenv has no PyYAML, and it is not the gateway workload, so the first command hands the same arguments to the gateway container. The container has the libraries and the SPIRE socket. `conf/` is mounted in that container at `/opt/app/conf`, so a path such as `conf/check.yaml.example` is the same file in both places.

## What minted means

Minted means Vault created a Postgres login for that role.

The check fetches a workload JWT for the audience `vault.syndic.example` and requires the subject to be the gateway SPIFFE ID, `spiffe://syndic.example/workload/pay-gateway`. It posts that JWT to Vault's JWT login, role `pay-gateway`. Vault accepts the subject and the audience and returns a token that can ask for database credentials.

For each role below, Vault then creates a Postgres user. The user has a generated name, a password, and a lifetime of two minutes. It inherits one grant:

| Vault role | What the new login can do | Query the check runs |
|------------|---------------------------|----------------------|
| `ap-invoice-match` | `SELECT` on vendors, purchase orders, and invoices | The `SELECT` in `connectors/invoice.yaml`, for invoice id 0 |
| `ap-receipt-match` | `SELECT` on receipts, and the purchase-order id and description | The `SELECT` in `connectors/receipt.yaml`, for receipt id 0 |
| `ap-invoice-record` | `SELECT` on vendors and purchase orders, and `SELECT` and `INSERT` on invoices | `SELECT id FROM vendors LIMIT 1` |

The name on the line is the Vault role. The generated Postgres user is not printed, and neither is the password or the lease id. Invoice id 0 and receipt id 0 are not rows in the ledger. An empty result is success. The query has to be one that role is allowed to run. A missing role, a login Vault rejects, or a query the login cannot run is `refuse:`.

`ap-invoice-match` and `ap-receipt-match` are the roles on the connectors. A published rule names a connector, and the check mints that connector's role once. `ap-invoice-record` is the `vault_role` on the invoice write. The check mints each write role even though no rule file names it. The probe is `probe` on that write, and for `ap-invoice-record` the check config can replace it with `record_probe`. The probe does not insert a row.

## What revoked means

Revoked means that login was removed before the next line.

Vault runs the role's revocation statements: it takes the grant back and drops the Postgres user. The password is gone. The check then mints a second login for the same role and reads `pg_roles`. The line `minted <role> and revoked, query ran, stamped <person>, absent from pg_roles` is printed only after the query has run, the session name matches the person, the revoke has succeeded, and that first login is gone from `pg_roles`. The person is `ledger.person`, or `alice` when the field is omitted. If the query fails, the check still revokes, and the line is a refusal instead of that sentence. If the revoke itself fails, the line is `refuse: Vault role <role> was minted and the revoke failed`. The login then lives until the two-minute lifetime. If the role is still in `pg_roles`, the line is `refuse: Vault role <role> is still in pg_roles after revoke`.

A real question uses the same order. The gateway mints the role, reads or writes the one row, revokes the role, and only then builds the answer the agent sees. The answer has no password, no role name, and no lease id. The check is that order, run on purpose, with no question and no model.

## The file pass

This pass reads the published rules in `RULES_DIR` and, unless the config says the store is the directory, `policy/tuples.yaml`. It does not call SPIRE, Vault, or OpenFGA.

The rules have to load. A fixture whose `payable` or reasons disagree with the evaluator, an unknown field, an expression that is not a comparison, or a file that has both conditions and a table is `refuse:`. Those are the same sentences the gateway uses when it refuses a file. Submit for review on the Rules tab prints them in red. What to change on the form is in [Plain English](./PLAIN_ENGLISH.md#when-a-condition-or-a-fixture-is-refused).

For each tool a published rule names, and for `console`, `search_policy`, `record_invoice`, and `decision-log`, the tuple file needs an `executor` tuple and an `allowed_group` tuple. A missing one is `tool <name> has no executor tuple` or `tool <name> has no allowed_group tuple`.

For each corpus a rule names, other than a closed corpus, the file needs a `reader_group` tuple and a `reader_agent` tuple. `payroll` is closed. A rule that names it is refused. A reader tuple on it is refused: `corpus payroll has a reader, and that corpus stays closed`.

The file pass also reads the payroll memo, the same way a publish does. The path is `rules.canary`, or `PAYROLL_PATH` when that field is omitted. The lab file is `corpus/payroll/staff-pay.md`. The string is fixed: `compensation figures`. It is not a field in the config. A question does not open this file. The check opens it once.

When the memo is there, two results are refusals. `payroll canary missing` means the file does not contain that string. `<rule> contains the payroll canary` means a clause or a decline copied it. Those are the same sentences publish uses, with the rule id named. When the memo is not at that path, the check skips it. Publish skips a missing memo the same way. A path that does not exist is a skip, so the path has to be the file you mean.

Three findings are warnings. The file is still valid.

| Warning | When it appears |
|---------|-----------------|
| A row cannot match under hit `first` | An earlier row is the same expressions, or a wider set, so the later row never wins |
| A row has the same expressions as an earlier row | The two rows match the same records |
| A word is an answer word and a decline word | A decline word wins, so that word never selects the clause |
| A reason is not produced by any fixture | The rule can give that reason, and no fixture's `reasons` list contains it |

The lab warning is the last of those. `ap.pay` can refuse an invoice with `invoice has no purchase order`. Fixtures 4411, 4412, and 4413 do not produce that reason.

## The live pass

This pass runs when the settings name Vault and OpenFGA. Each one that is unset is a warning, and the command can still end `check ok`. `tuples: store` with no store is a refusal, because the directory was not read.

SPIRE has to issue a JWT whose subject is the gateway id in the config. A different subject is `SPIRE issued <id>. The gateway identity is <expected>`. No JWT at all is `SPIRE did not issue a workload JWT`.

Vault then mints and revokes, as above.

OpenFGA is read, not written. With `tuples: file`, which is the lab, every tuple in `policy/tuples.yaml` has to be in the store. A file tuple the store does not have is a refusal. A store tuple the file does not have is a warning. A reader on a closed corpus in the store is a refusal even when the file is clean.

The lab then runs the allow and deny list below. `install` uses the same list. A result that differs is `refuse:` and names the user, the relation, the object, what the store returned, and what was expected. `tool:console` is the exchange. Alice and the auditor may enter. Bob may not. The notes bot may not run that exchange.

| Who | Relation | Object | Result |
|-----|----------|--------|--------|
| `user:alice` | asker | `tool:console` | allow |
| `user:bob` | asker | `tool:console` | deny |
| `user:auditor` | asker | `tool:console` | allow |
| `user:alice` | asker | `tool:match_invoice` | allow |
| `user:bob` | asker | `tool:match_invoice` | deny |
| `user:alice` | asker | `tool:record_invoice` | allow |
| `user:bob` | asker | `tool:record_invoice` | deny |
| `agent:ap-agent` | executor | `tool:record_invoice` | allow |
| `user:auditor` | asker | `tool:match_invoice` | deny |
| `agent:ap-agent` | executor | `tool:match_invoice` | allow |
| `agent:notes-bot` | executor | `tool:match_invoice` | deny |
| `agent:notes-bot` | executor | `tool:console` | deny |
| `user:alice` | asker | `tool:match_receipt` | allow |
| `user:bob` | asker | `tool:match_receipt` | deny |
| `agent:ap-agent` | executor | `tool:match_receipt` | allow |
| `agent:notes-bot` | executor | `tool:match_receipt` | deny |
| `user:alice` | reader | `corpus:ap` | allow |
| `user:alice` | reader | `corpus:payroll` | deny |
| `agent:ap-agent` | reader_agent | `corpus:payroll` | deny |
| `user:auditor` | asker | `tool:decision-log` | allow |
| `user:alice` | asker | `tool:decision-log` | deny |

Alice, Bob, the auditor, the AP agent, and the notes bot are the lab's regression. A directory that changes one of those results fails this list. Their own list is the `expect` field below.

## The config file

`--config` or `CHECK_CONFIG` points at a YAML file. `conf/demo/check.yaml` is the laptop filled in. `conf/real/check.yaml` is the same fields for the services you already run, with `tuples: store`. `conf/check.yaml.example` is the laptop list under the older path. Leave out a block, or a field, and the check keeps the value the gateway process already has from its environment. An unknown field is a refusal, so a typo does not silently keep the lab value.

```bash
python -m gateway check --config conf/demo/check.yaml
```

`conf/check.yaml` is not created for you. Copy the example and change the fields you are replacing.

### spire

| Field | Lab value | What it is |
|-------|-----------|------------|
| `socket` | `/opt/spire/sockets/agent/api.sock` | The workload API the process uses to fetch its JWT |
| `trust_domain` | `syndic.example` | Used when `gateway_id` is omitted, to build `spiffe://<trust>/workload/pay-gateway` |
| `gateway_id` | `spiffe://syndic.example/workload/pay-gateway` | The subject the JWT has to have |
| `audience` | `vault.syndic.example` | The audience of that JWT. Vault's bound audience has to be the same string |

### vault

| Field | Lab value | What it is |
|-------|-----------|------------|
| `addr` | `http://vault:8200` | Where the gateway logs in. Inside the lab this is the Vault container, not host port 8211 |
| `login_role` | `pay-gateway` | The JWT auth role. The running gateway reads `VAULT_LOGIN_ROLE` and uses the same name |
| `record_role` | `ap-invoice-record` | The database role for the record lookup. The gateway reads `VAULT_RECORD_ROLE` |
| `record_probe` | `SELECT id FROM vendors LIMIT 1` | The statement that proves the record role can read vendors. It does not insert. The gateway reads `RECORD_PROBE_SQL` when the field is omitted |

The match roles are not fields. They live on the connectors: `ap-invoice-match` and `ap-receipt-match`. A new connector brings its own role and its own query, and the check mints that role when a published rule names the connector.

### ledger

| Field | Lab value | What it is |
|-------|-----------|------------|
| `host` | `postgres` | Where the minted login connects |
| `port` | `5432` | The Postgres port inside the lab network. It is not published on the host |
| `database` | `payables` | The database name |
| `person` | `alice` | The name stamped on the session for the probe. The check reads it back. A pass says `stamped` and this name |

The password is the one Vault just minted. The check does not use the database password from the environment.

### openfga

| Field | Lab value | What it is |
|-------|-----------|------------|
| `url` | `http://openfga:8080` | Where OpenFGA answers. `FGA_API_URL` when the field is omitted |
| `store_id` | the id in the gateway environment | `FGA_STORE_ID`. The example leaves it out so the running store is used |
| `model_id` | the id in the gateway environment | `FGA_MODEL_ID` |
| `tuples` | `file` | `file` compares `policy/tuples.yaml` to the store. `store` does not read that file |
| `expect` | omitted | Omitted uses the lab allow and deny list. `none` skips it. A path is their list |

`tuples: store` asks the store the questions the rules imply. Each tool needs an executor and an allowed group. Each corpus that is not closed needs a reader group and a reader agent. A closed corpus with a reader is refused. Use this when their directory writes OpenFGA and does not keep `policy/tuples.yaml`.

An assertion file is a list:

```yaml
- user: user:alice
  relation: asker
  object: tool:console
  allow: true
- user: user:bob
  relation: asker
  object: tool:console
  allow: false
```

`user`, `relation`, and `object` are the OpenFGA check. `allow` is true or false. The path is relative to the config file.

### rules

| Field | Lab value | What it is |
|-------|-----------|------------|
| `closed` | `payroll` | Corpora that must have no reader. A rule that names one is refused |
| `canary` | `/opt/app/corpus/payroll/staff-pay.md` | The closed memo. The check requires `compensation figures` in that file and in no clause or decline. Omitted, the check uses `PAYROLL_PATH`. A path that is not a file skips this check |
| `tools` | `console`, `search_policy`, `record_invoice`, `decision-log` | Tools the gateway exposes that are not named by a rule file. Each still needs an executor and an allowed group. Tools named by published rules are added to this list |

## What the check leaves in place

A passing check writes nothing. The published YAML, the tuple file, the store, and the ledger rows stay as they were. The Postgres users it created are dropped. A failing check writes nothing either. The previous rules keep running.

The command does not publish a rule, does not reload the gateway, and does not pay a vendor.
