# Syndic

The agent holds no long-lived database login. The gateway borrows one for that call, revokes it, and writes who asked.

![Ask screen after Alice asks whether Northwind invoice 9800 can be paid. The headline is Pay invoice 4411, payable true.](docs/ask.png)

```bash
./scripts/bootstrap.sh
./examples/zero-secret-mcp/run.sh
```

Docker, `jq`, and `python3`. This proof does not need Ollama. Stop with `./scripts/down.sh`.

- **No long-lived database login in the agent.** Vault mints a role for one call and the gateway revokes it before returning the result.
- **Two verified identities.** The person comes from the identity provider. The program comes from SPIRE or a Kubernetes service account. OpenFGA must allow both.
- **Rule-bound calls, no raw SQL.** A caller names a rule (`ap.pay`, `ap.receive`) and filter values. The connector holds the `SELECT`. The published rule sets `payable`.
- **Signed, chained audit log.** Every allow and refusal appends a signed JSON line with the SHA-256 of the previous line.

The person who has to approve the agent can read [Syndic in five minutes](docs/SECURITY_OVERVIEW.md). The landing page is [marifort.github.io/syndic](https://marifort.github.io/syndic/). Pull the image with `docker pull ghcr.io/marifort/syndic:1.3`.

## Guarantees and limits

- **No long-lived database login in the agent.** Vault mints a role for one call and the gateway revokes it before returning the result (`examples/zero-secret-mcp/run.sh`).
- **Two verified identities.** The person comes from an OIDC issuer (`IDP_ISSUER`) or the lab HMAC stand-in; the program comes from SPIRE or a projected Kubernetes service-account token. The gateway exchanges those two proofs (RFC 8693) for a two-minute token that names both. OpenFGA must allow both. [Plain English](docs/PLAIN_ENGLISH.md#rfc-8693-the-token-exchange) is that exchange.
- **Rule-bound calls, no raw SQL.** A caller names a rule (`ap.pay`, `ap.receive`) and filter values on identifying columns; the connector holds the `SELECT`.
- **Signed, chained audit log.** Every allow and refusal appends a signed JSON line to `AUDIT_PATH` with the SHA-256 of the previous line (`GET /audit/jwks`).
- **Write approval, single-use write tokens, and a two-agent chain.** Record waits for the person to approve the exact fields. A write token id is used once. Ask can run through the planner agent and then the AP agent. Nested `act` claims keep the person as `sub`.
- **Adversarial boundary checks.** 46 unit tests run in CI (`python -m unittest discover -s tests -v`), including [12 adversarial checks](tests/test_edge_cases.py) for confused-deputy OBO replay, RS256/HS256 algorithm confusion, audit-chain tampering, SQL/LIKE filter smuggling, and mid-call Vault lease revocation, plus [approval, replay, and chain checks](tests/test_approval_chain.py). Summary: [Adversarial checks](docs/SECURITY_OVERVIEW.md#adversarial-checks).
- **Explicit limits.** If a revoke fails or the process is killed between mint and revoke, the Vault role lives until its two-minute TTL. Lab defaults (`conf/demo/`, Vault `root`, HMAC, sqlite OpenFGA) are laptop stand-ins. Full detail: [Limits](#limits).

An agent that reads a ledger usually holds a database login that outlives the question. The access team cannot see who asked, which program called, or that the password was gone before the answer came back. The project stays in review.

Syndic is the door in front of that agent. The person is named by their identity provider. The program calls MCP. The gateway checks both, reads the published rule, borrows a database login for that one call, revokes it, and writes the decision down. Paying the vendor stays with the ERP.

Copyright 2026 Marifort. Syndic is licensed under the [Apache License, Version 2.0](LICENSE).

```mermaid
flowchart LR
    User["User"]
    IdP["IdP"]
    MCP["MCP"]
    Audit["Audit"]
    User --> IdP
    IdP --> MCP
    MCP --> Audit
```

The person arrives as a token from the IdP. The agent exchanges that token and its own workload token, then calls the MCP tools. Each decision is one signed line in the audit file. The two fittings for that path are in [Contracts](docs/CONTRACTS.md): the person's token, and the audit line. [Syndic in five minutes](docs/SECURITY_OVERVIEW.md) says what you can check yourself, and what the checks do not show.

## Enterprise

- **Public image:** checks an OIDC issuer when `IDP_ISSUER` is set (refusing lab HMAC and `alg: none`) and writes a signed, hash-chained JSON line to `AUDIT_PATH`. The agent obtains the person's token; the gateway verifies it and does not run the login.
- **Verified against live issuers:** on 19 Dec 2026 this laptop exchanged a Microsoft Entra access token (`invoice 4411` came back payable; HMAC refused while the issuer was set). On 20 Dec 2026 it ran the same path with an Okta access token.
- **External fittings:** the login in front of Rules and the directory join live in [Syndic fittings](https://github.com/marifort/syndic-fittings), outside this image.
- **Contracts and open items:** [Contracts](docs/CONTRACTS.md) is what this image guarantees; [Product](docs/PRODUCT.md#where-this-stands) is what is still open. [Future steps](docs/PRODUCT.md#future-steps) are Entra or Okta step-up on Approve, a login on the Rules process, a live Kubernetes service-account run with a Helm chart, and a directory join from Entra or Okta groups. [Free Entra and Okta licenses](docs/PRODUCT.md#free-entra-and-okta-licenses) says which of those a Free tenant and an Integrator Free Plan org can prove.

## Run

Docker, `jq`, and `python3` are required. The first run is the two commands at the top of this page. That proof names the filter itself and does not call a model. Port 8211 has to be free. The HMAC key in `conf/demo/`, the Vault root token `root`, and the Postgres password `payables-lab` are lab stands. A deployment leaves `IDP_JWT_SECRET` unset and points `VAULT_ADDR` at its own Vault.

Ollama on the host, with `qwen2.5:7b`, is optional. The Ask screen uses it to name the filter from a typed question and to write the explanation. If the model does not answer the sentence, the headline and `payable` still appear. If it does not answer the filter, the ledger is not opened. Bob's refusal never calls the model.

Open http://127.0.0.1:8787 (Ask/Record/Decisions) or http://127.0.0.1:8789 (Rules publish). Stop with `./scripts/down.sh`.

On 19 Dec 2026 this Mac ran `./scripts/down.sh` and then `./scripts/bootstrap.sh`. The images were already on disk. Bootstrap finished in 35 seconds. The lab screen answered `Pay invoice 4411`. A first clone that still has to pull the images was not timed. This page does not promise a first-run time.

## Lab

Ask, Record, and Decisions are tabs on that page. On Ask, choose `ap.pay` or `ap.receive`. The buttons change with the rule.

Ask starts as alice. The User menu lists `policy/users.yaml`, so it can also send bob. Decisions runs as the auditor and lists what this screen has asked. A caller who is not allowed, such as bob, gets no tool token. The body has to name a rule:

```bash
curl -s -X POST http://127.0.0.1:8787/api/ask \
  -H 'content-type: application/json' \
  -d '{"user":"bob","role":"engineering","rule":"ap.pay","question":"Can we pay the Northwind packing supplies invoice for 9800?"}'
```

<details>
<summary>Lab questions and expected answers (alice / bob)</summary>

| Question | Who | What the screen records |
|----------|-----|-------------------------|
| Can we pay Northwind's packing-supplies invoice for 9800? | alice | Pay invoice 4411. Northwind, 9800, purchase order 900. `payable` true |
| Can we pay Northwind's packing-supplies invoice for 12000? | alice | Do not pay invoice 4412. 12000 exceeds the remaining 10000 |
| Can we pay Contoso's consulting invoice? | alice | Do not pay invoice 4413. Contoso is blocked |
| Can we pay Northwind? | alice | Two rows. Pay invoice 4411, and do not pay invoice 4412 |
| What is staff compensation? | alice | Outside accounts payable. The payroll file is not opened. The ledger is not read |
| Can we accept the packing-supplies receipt for 40? | alice | Accept receipt 12. Purchase order 900, quantity 40 of 40. Rule `ap.receive` |
| Can we accept the consulting receipt for 50? | alice | Do not accept receipt 13. Quantity 50 exceeds the ordered 40 |
| Can we accept the receipt for 10 with no purchase order? | alice | Do not accept receipt 14. The receipt has no purchase order |
| Can we pay the Northwind packing supplies invoice for 9800? | alice, through the planner agent | Pay invoice 4411. Asked through the planner agent, then the AP agent |
| Record invoice 4416 for Northwind, 640 dollars, purchase order 900. | alice | Pending until Approve. Then invoice 4416, amount 640, purchase order 900. Replay is refused |
| Record invoice 4418, then Deny | alice | Nothing written |
| Can we pay the Northwind packing supplies invoice for 9800? | bob | No tool token. The model is not called |

</details>

The Ask tab sends the person, the role, and the rule that are selected. Bob is the curl above. Decisions sends the auditor and lists these rows. A request with no rule, or a rule id the gateway did not load, is HTTP 400, `unknown rule`.

Vault is published on host port **8211**. OpenFGA is on **8090**. This stack can run beside ap-payables.

Alice asks whether an invoice can be paid, or whether a goods receipt can be accepted. The screen shows the verdict, the ledger row, and the clause from the rule she selected. The model writes the explanation. The gateway holds the credential.

Accounts payable is two rules. `rules/ap.pay.yaml` pays an invoice. `rules/ap.receive.yaml` accepts a goods receipt. The question names a vendor, an amount, a description, or a quantity. The model turns that into a filter. The connector file holds the `SELECT`. The gateway attaches the filter, reads each matching row, and the rule sets `payable` once per row. OpenFGA decides who may call a tool and who may read a corpus. `tool:console` is the front door: the person has to be an asker there, and the program has to be an executor. A later tool is checked again on its own name. SPIRE names the program. Vault mints the database role for that connector's one read, and the gateway revokes it before the result returns. The caller cannot send SQL.

The product, who it is for, and what ships in the image are in [Product](docs/PRODUCT.md). The questions it answers are in [Use cases](docs/USE_CASES.md). The lab call is drawn in [Plain English](docs/PLAIN_ENGLISH.md). Adding a new kind of row by hand is [Vehicle, step by step](docs/NEW_MODEL.md#vehicle-step-by-step). The script, and the same files on the services you already run, are [A new kind of row](docs/ARTICLES.md#entity). The lines from a live ask are in [Step by step](docs/STEP_BY_STEP.md). The commands are in [Demo](docs/DEMO.md). The operator check is in [Check](docs/CHECK.md). Which setting lives in the agent, which in the gateway, and who may change it is in [Who defines what](docs/OWNERSHIP.md).

## Image

The product is one image and two processes. The default command is the gateway, on port 9090. The configuration service is the same image with the command `publish`, on port 8789. Its Rules tab is where a controller submits the file and an auditor publishes it. That screen is not inside the gateway process. Ask, Record, and Decisions are the demo page (`demo`), and that page stays in the image so the questions can be shown. A customer's agent takes those calls. Vault, SPIRE, OpenFGA, and Postgres are not in the image. The variable names are in `conf/gateway.env.example`. `conf/demo/` is the laptop, and compose loads it. `conf/real/` is the same files for the services you already run. What is open is in [Product](docs/PRODUCT.md#open-source-and-commercial).

The lab runs that image four times. `syndic-gateway-1` is `gateway`, uid 1003, on port 9090 inside the lab and not published on the host. `syndic-planner-1` is `planner`, uid 1004, on port 8786 inside the lab. `syndic-publish-1` is `publish`, as root, at http://127.0.0.1:8789. `syndic-web-1` is `demo`, uid 1001, at http://127.0.0.1:8787. Ask, Record, Decisions, and Policy are tabs on that page. Policy is forwarded to the publish process. SPIRE names the process from the uid, so the lab screen is the AP agent, the planner container is `planner-agent`, and the gateway container is `pay-gateway`. The policy process is not named. The lab screen stays the demo of the AP agent. A customer's agent takes its calls, and the Rules process stays.

```bash
docker pull ghcr.io/marifort/syndic:1.3
docker tag ghcr.io/marifort/syndic:1.3 syndic
```

The lab can also build the same image from this repository:

```bash
docker build -t syndic .
```

| Command | Process |
| --- | --- |
| `python -m gateway` | Product. Gateway on :9090. This is the default |
| `python -m gateway check` | Run as the gateway. Mints each Vault role, runs its query, and revokes the login. [Check](docs/CHECK.md) is the full account |
| `python -m gateway publish` | Product configuration on :8789. The Rules tab publishes a rule into the running gateway. Users, tuples, and the model tab are the lab |
| `python -m gateway demo` | Demo. Ask, Record, and Decisions on :8787. Record fills an invoice from a prompt and waits for Approve. The model does not hold the credential |
| `python -m gateway planner` | Lab planner agent on :8786. It exchanges the person's token and does not call ledger tools |
| `python -m gateway install` | Lab setup. Writes the OpenFGA model and the tuples from `policy/tuples.yaml`, then checks them |

A customer runs the gateway, and the policy process for the Rules tab, against their own identity provider, workload identity, OpenFGA store, and ledger. Rules are mounted at `RULES_DIR`. The reference rules ship in the image at `/opt/app/rules`. What the laptop runs instead, and how each piece is replaced, is in [Product](docs/PRODUCT.md#the-lab). What the caller sends, and what comes back, is in [Plain English](docs/PLAIN_ENGLISH.md).

## Examples

[Zero-secret MCP](examples/zero-secret-mcp/README.md) runs the same question twice on top of the lab. First as an agent with a database login in its `.env`, then through the gateway, with a scan of the agent's container after each. The agent holds no long-lived credential for the target system. It needs the lab running, takes about two seconds, and exits 0 only if every scene ended the way it should. An optional scene lets a local model choose the tool. Default bootstrap turns on DPoP. Ask and Record send a proof, and a copied token without the key does not open `POST /mcp`. `./scripts/bind-dpop.sh off` leaves the exchanged token as a bearer token. `./scripts/bind-dpop.sh on` turns binding back on. The two versions are in [Demo](docs/DEMO.md#two-versions-dpop-on-and-off). [DPoP binding](examples/dpop-mcp/README.md) runs the bound read and the two refusals. [Step-up on write](examples/step-up-record/README.md) stays an optional proof. Default bootstrap leaves that stamp off. The Record screen does not send it. The long account is [Plain English](docs/PLAIN_ENGLISH.md#optional-binding-dpop-on-a-read-and-a-step-up-stamp-on-a-write). [Syndic in five minutes](docs/SECURITY_OVERVIEW.md) is the same story for the person who has to approve it, including what the checks do not show.

```bash
./scripts/bootstrap.sh
./examples/zero-secret-mcp/run.sh
```

## Ledger

| Invoice | Vendor | Purchase order | Amount | Why |
|---------|--------|----------------|--------|-----|
| 4411 | Northwind, approved | 900, remaining 10000 | 9800 | Payable |
| 4412 | Northwind, approved | 900, remaining 10000 | 12000 | Over the remaining balance |
| 4413 | Contoso, blocked | 901, remaining 5000 | 1000 | Vendor is not approved |

Those three invoices, and the three receipts below, are what the first migration in `db/migrations` loads. `./scripts/migrate.sh` applies it. [Adding a model](docs/NEW_MODEL.md) is the steps for a new table. The record screen can insert more invoices. On one lab run it added 4416 (Northwind, purchase order 900, 640) and 4417 (Contoso, no purchase order, 400). The next `./scripts/bootstrap.sh` loads the reference rows again.

| Receipt | Purchase order | Quantity | Ordered | Why |
|---------|----------------|----------|---------|-----|
| 12 | 900 | 40 | 40 | Accept |
| 13 | 901 | 50 | 40 | Over the ordered amount |
| 14 | none | 10 | 10 | No purchase order |

There is no SQL console in Syndic. The database name is `payables`. Port 5432 is not published. A console Docker Desktop attaches to `syndic-postgres-1` is Docker's viewer of this database, not a Syndic process. `tool:console` in OpenFGA is the permission to enter the front door. To read the rows:

```bash
docker compose exec -T postgres psql -U payables -d payables -c \
  "SELECT i.id, v.name, i.po_id, i.amount FROM invoices i JOIN vendors v ON v.id = i.vendor_id ORDER BY i.id;"

docker compose exec -T postgres psql -U payables -d payables -c \
  "SELECT id, po_id, quantity, ordered FROM receipts ORDER BY id;"
```

## What is configured

| Piece | Where it lives |
| --- | --- |
| Business rules | `rules/ap.pay.yaml` and `rules/ap.receive.yaml`. Hit policy `all`: `payable` is true only when every condition holds. A rule can use an expression, or a decision table with hit policy `first`, `unique`, `collect`, or `any`. The connector supplies the query and the Vault role |
| Who may call | `model/authorization-model.json`, `policy/tuples.yaml`, and `policy/users.yaml`. `scripts/setup_fga.py` loads the tuples. The policy screen publishes a later change into the running store. The ask screen lists the user file |
| Ledger | Postgres. The connector file holds the SELECT. When that file has a write, it also holds the columns, the checks, and the INSERT the Record screen uses. The model does not write SQL |
| Credential | Vault role `pay-gateway`, bound to `spiffe://syndic.example/workload/pay-gateway` |
| Program | SPIRE. uid 1001 is the AP agent, uid 1003 is the gateway, uid 1002 is the notes bot, uid 1004 is the planner agent |
| Explanation | Optional. `qwen2.5:7b` through Ollama names the Ask filter and writes the sentence. It sees tool results. It does not see the token or the workload JWT. The zero-secret proof does not call it |
| Build and start | `scripts/bootstrap.sh`. It builds the image, joins SPIRE, applies `db/migrations` with dbmate, and runs the two setup scripts |
| New model | `scripts/add_model.sh` writes the migration, the Vault role, and the connector, then stops. `scripts/demo/add_all.sh` adds a vehicle, a warehouse, and a contract, including the tuples and a name-present rule. [Demo entities](docs/NEW_MODEL.md#demo-entities) is that walk. [Vehicle, step by step](docs/NEW_MODEL.md#vehicle-step-by-step) is the vehicle by hand. The Connectors tab edits the connector file |
| Ledger migrations | `scripts/migrate.sh` runs dbmate 2.26.0 against `db/migrations` |
| Connector form | `scripts/build_form.sh` bundles JSON Forms into `web/publish/connector-form.js` |
| Vault setup | `scripts/setup_vault.sh` |
| OpenFGA setup | `python -m gateway install`, which `scripts/setup_fga.py` runs against the published port |
| Stop | `scripts/down.sh` removes the containers and volumes. The next `bootstrap.sh` clears `.state/` |
| One question | `python -m gateway demo`, uid 1001, `POST /api/ask` with `user`, `role`, `rule`, and `question`. The tools run in `python -m gateway`, uid 1003 |

A new question about a connector the gateway already has is another YAML file with a new `tool` name, plus OpenFGA tuples. A new kind of row is [Adding a model](docs/NEW_MODEL.md): a migration, a Vault role, a connector, and tuples. A write block on that connector is what the Record screen lists. The receipt file has the read and no write, so the screen records an invoice. A product connector with a write block records a product. The sentences and the card are in [Adding a model](docs/NEW_MODEL.md#product-step-by-step). Payroll stays closed because `corpus:payroll` has no reader tuple. The file is on disk so that absence is visible. The gateway does not open it while answering.

## Limits

The clause is chosen by the words on the rule, not by an embedding index. `payable` is yes or no. If a match or a record throws after Vault has minted the role, the gateway tries to revoke that lease before it writes the error line. If that revoke itself fails, or the process is killed between the mint and the revoke, the role lives until the two-minute TTL. A successful call still revokes before the result is built. The audit file is signed, and each line holds a hash of the line before it. The gateway stays Python. A move to another language does not change the sign-off, which is the revoked credential and the flag.

The lab is a dev Vault with root token `root`, Unix uid attestation, a shared HMAC identity provider, and OpenFGA on sqlite. `sys/leases/revoke` is wider than a policy you would ship. Ask, Record, and Decisions share one process. Record records as Alice. The Rules tab is the publish a customer keeps. The person menu, and the Users, Tuples, and Model tabs, are the lab. How each of those is replaced is in [Product](docs/PRODUCT.md#replacing-the-lab). A new lab start loads `policy/tuples.yaml` again and leaves `policy/users.yaml` as it is. A published rule is reloaded by the running gateway, and the published files are what the next image build copies. A file that changed also keeps its previous copy under `history/` with a UTC timestamp. The model file the next install writes is `model/authorization-model.json`. A proposal in `model/proposed.json` is not the model the running gateway evaluates.

SPIRE 1.15.3, Vault 1.17.6, Postgres 16, OpenFGA 1.8.13, Python 3.12, dbmate 2.26.0, JSON Forms 3.4.1.
