# Zero-secret MCP: an agent with no database login

The security team stopped the agent pilot. The developers had put a database password, or an API key, in the agent's `.env` file. Whoever can read that file, or that agent's environment, has the login. It does not expire. The database cannot tell which person was behind a call.

This example runs the same question two ways, on your laptop, and shows the difference.

| | Before | After |
|---|---|---|
| Where the login lives | A `.env` file in the agent | Nowhere in the agent |
| How long it works | Until someone changes it | One query, then Vault drops it |
| Who the database sees | A shared account | A one-query login. The session is stamped with the person's name |
| What the agent can ask for | Anything the account can do | Only the named tools the gate offers |
| What is written down | Nothing | Who asked, which program, which rule, which clause |

**The claim, in one sentence.** The agent holds no long-lived credential for the target system. Its only credentials are a two-minute workload token from SPIRE and a two-minute delegated token from the gateway.

**What it does not claim.** It does not say there are no secrets anywhere in the system. The gateway is the trusted part and it holds keys. See [What this does not prove](#what-this-does-not-prove).

## Run it

You need Docker, `jq`, and `python3`. The lab has to be running first. Default bootstrap sets `BIND_DPOP=1`. If binding is off, run `./scripts/bind-dpop.sh on` first. Ollama is optional.

```bash
./scripts/bootstrap.sh                          # once. Starts the lab
./examples/zero-secret-mcp/run.sh               # the scripted agent
./examples/zero-secret-mcp/run.sh --with-ollama # adds a scene where a model chooses the tool
```

Measured on one MacBook, 13 Dec 2026, with the Docker images already on disk: bootstrap took 29 seconds, the example takes about 2 seconds, and with the model about 6 seconds. A first run on a machine that has to pull the images and the model will take longer. That was not measured.

The script exits 0 only when every scene ends the way it should. It can be used as a test.

The model scene needs Ollama on the host with `qwen2.5:7b`, the same as the lab screen. Without `--with-ollama` nothing here needs it.

Stop with `./scripts/down.sh`. The example's own containers are removed when `run.sh` ends.

## What you will see, step by step

Each scene prints what the agent did and what the gate answered. This is the output of a real run, trimmed where noted.

### 1. Before: an agent with a login in its `.env`

```
legacy agent connected as payables from a .env file
it can read 3 invoices and see 7 tables. Superuser: yes
the login does not expire, and the database sees no person behind it
Now look inside that container the way a reviewer, or an attacker, would:
scanned    environment (8 variables) and 128 files under /opt /home /root /tmp /var/tmp /etc /run /srv /usr/local/etc
checked    3 known secret values, credential-like names, private keys, .env and .pgpass files
found      /opt/legacy/.env contains a known secret value
found      /opt/legacy/.env is a credentials file by name
RESULT scan found 2
```

The "legacy" agent is `legacy/legacy_agent.py`. It reads `legacy/.env`, which holds the lab database login from `docker-compose.yml`, and connects directly. That is the pattern the example replaces. The scan finds the login by name and by value. This scene must find it. If it does not, the scan is broken and the script fails.

### 2. After: the same question through the gate

Alice, in accounts payable, asks the same thing. The agent is `agent/agent.py`.

```
person     token read from standard input. Not stored.
workload   spiffe://syndic.example/workload/ap-agent
spire      allow jwt-svid on spiffe://syndic.example/workload/ap-agent. Workload verified for audience pay-gateway
token      allow exchange on syndic. Assertion accepted. Audience syndic. Actor spiffe://syndic.example/workload/ap-agent
openfga    allow member on group:accounts-payable. alice is a member of accounts-payable
openfga    allow allowed_group on tool:console. accounts-payable has allowed_group on tool:console
openfga    allow asker on tool:console. caller allowed on tool:console
openfga    allow executor on tool:console. agent:ap-agent may executor tool:console
gateway    issued a two-minute delegated token for this person through this workload
tools      search_policy, list_decisions, match_invoice, match_product, match_receipt, match_vehicle, record_invoice, record_product, record_vehicle

question   Can we pay Northwind's packing-supplies invoice for 9800?
call       match_invoice {"where": [{"column": "vendor", "op": "contains", "value": "northwind"}, {"column": "amount", "op": "eq", "value": 9800}]}
openfga    allow ... on tool:match_invoice          (four lines, one per check)
spire      allow jwt-svid on spiffe://syndic.example/workload/pay-gateway. Gateway workload JWT for audience vault.syndic.example
vault      allow SELECT on invoices, vendors, purchase_orders. Session stamped alice. Credential revoked before the result returned.
rule       allow ap.pay@2 on invoice. 1 rows. 4411 true
answer     Pay invoice 4411 (payable: True)
RESULT allow Pay invoice 4411
```

Read it from the top.

1. The agent gets its workload token from SPIRE. SPIRE names the program from its Unix user id. Nothing is read from disk.
2. The person's token is read once from standard input. It comes from the identity stand-in (see [Lab stand-ins](#lab-stand-ins)), not from a key the agent holds.
3. The agent posts both to `POST /oauth/token`. This is an OAuth 2.0 Token Exchange (RFC 8693): two proofs in, one new token out. The person's token is `subject_token`. The SPIFFE JWT is `actor_token`. The gateway checks the workload token against SPIRE's published keys, checks the person's token, and asks OpenFGA about `tool:console`: may this person enter, and may this program run that exchange. A pass issues a two-minute token. Alice stays `sub`. The AP agent becomes `act`. The person's original token is not sent to the tools. A later tool is checked again on its own name. [Plain English](../../docs/PLAIN_ENGLISH.md#rfc-8693-the-token-exchange) is the same exchange.
4. The agent lists the tools. The names, the filters, and the SQL belong to the gate. The agent only sees names and a schema.
5. The agent calls `match_invoice` with a filter. It sends no SQL.
6. The gateway logs into Vault with its own workload token, gets a database login for that one query, runs the fixed `SELECT` from `connectors/invoice.yaml`, and revokes the login before it answers. The `vault` line says so. The session is stamped with the person's name (`application_name`), so the database can say which person was behind the call, even though the login itself is a throwaway.
7. The rule `ap.pay` sets `payable`. The answer comes back with the clause.

### 3. The login is gone

```
Vault role v-jwt-spif-ap-invoi-...: 0 rows in pg_roles
```

The script reads the role name the gateway recorded in `.state/last_role.txt` and asks Postgres whether it still exists. It does not. The agent never held it.

### 4. A person who may not use the tool

Bob is in engineering. His token is valid. The agent is the same program.

```
openfga    deny  allowed_group on tool:console. caller denied. engineering has no allowed_group on tool:console
openfga    deny  asker on tool:console. caller denied. bob is not a member of an allowed group for tool:console
openfga    allow executor on tool:console. agent:ap-agent may executor tool:console
gateway    refused the exchange: caller denied. engineering has no allowed_group on tool:console
RESULT refused exchange caller denied. engineering has no allowed_group on tool:console
```

The agent is allowed. Bob is not. No delegated token is issued, so the agent has nothing to call a tool with. This is the point of acting for a person: the agent cannot do for Bob what Bob may not do. The refusal is written to the gate's audit file.

### 5. An agent that tries to sign a person itself

```
person     no token from the identity provider. Signing one for alice with a guessed key.
token      deny  assertion on oauth/token. invalid subject token
RESULT refused exchange invalid subject token
```

The agent has no key that signs a person, so it signs with a guess. The gateway refuses, and writes the refusal to its audit file. The person is empty, because their token did not verify and an unverified name is never logged as a person. The program is named, because its workload token did verify:

```
audit file: {"subject":"","actor":"ap-agent","decision":"block","reason":"invalid subject token"}
```

In the lab's own screen this refusal cannot happen, because that page also plays the person's browser and holds the signing key. This example removes that key from the agent on purpose.

### 5b. A program SPIRE did not register

Alice's token is real. The workload token is not one SPIRE issued.

```
workload   presenting a token SPIRE did not issue
spire      deny  jwt-svid on pay-gateway. unknown signing key None
RESULT refused exchange unknown signing key None
audit file: {"subject":"alice","actor":"","decision":"block","reason":"unknown signing key None"}
```

The person is known, so the audit line names Alice. The program is not known, so the actor is empty. Both scene 5 and 5b fail the run if the refusal is missing from the audit file.

### 6. A model chooses the tool (`--with-ollama`)

The agent gives the question and the tool list to a local model. The model returns a tool name and arguments. The model never sees the person's token or the workload token. The agent drops optional fields the model left null, as agent frameworks do, and sends the call. The gateway checks every argument again.

```
model      qwen2.5:7b reads the question and the tool list. It never sees a token.
model      chose {"name": "match_invoice", "arguments": {"where": [{"column": "vendor", "op": "eq", "value": "Northwind"}, {"column": "description", "op": "eq", "value": "packing-supplies"}, {"column": "amount", "op": "eq", "value": 9800}]}}
vault      allow SELECT on invoices, vendors, purchase_orders. Session stamped alice. Credential revoked before the result returned.
rule       allow ap.pay@2 on invoice. 1 rows. 4411 true
RESULT allow Pay invoice 4411
```

A small model can make up arguments. In an earlier run it sent `"invoice_id": null`, and the gateway refused with `invoice_id must be an integer`. The agent gives the refusal back to the model and tries once. Both outcomes, an answer and a refusal, count as a pass for this scene, because both show the gate doing its job. A crash fails it.

### 7. Look inside the zero-secret agent afterwards

```
scanned    environment (12 variables) and 126 files under /opt /home /root /tmp /var/tmp /etc /run /srv /usr/local/etc
checked    3 known secret values, credential-like names, private keys, .env and .pgpass files
found      nothing
RESULT scan clean
```

The scan runs inside the agent's own container, after everything above. It looks for the lab's secret values (the HMAC key for the person's assertion, the database password, the Vault database account password) by value. It also looks for credential-like environment variable names, private keys, `.env` and `.pgpass` files, and lines that look like `password=...` in config files. The numbers vary a little by machine.

The last lines of the run show the gate's own audit file: the decision for Alice and the refusal for Bob.

## What this does not prove

Read this before you quote the result.

1. **A scan is not a proof.** It checks the environment and files this user can read in this container. It cannot see process memory, other containers, or what SPIRE would hand out on request. The agent holds a two-minute workload token and, for the length of the call, the person's token. That is the design, and it is why they expire.
2. **The gateway holds keys.** In the lab, `conf/demo/gateway.env` holds the HMAC key for the person's assertion (`IDP_JWT_SECRET`), and `scripts/setup_vault.sh` uses the Vault dev root token `root`. This example still mints the person with that HMAC key. The gateway signs the delegated token with a key only it holds. `GET /oauth/jwks` is the public key. The claim is about the agent, not the whole system. A deployment sets `IDP_ISSUER` and leaves the HMAC key unset. A separate laptop run exchanged an RS256 token against keys served inside the gateway container. On 19 Dec 2026 another laptop run exchanged one Microsoft Entra access token. On 20 Dec 2026 another laptop run exchanged one Okta access token. This example still mints the person with the lab HMAC key. The agent obtains that token. The gateway verifies it.
3. **A refusal that is not a decision about a known person has an empty field.** For a forged person token the audit line has no subject. For an unregistered workload it has no actor. That is deliberate: the log does not record a name it could not verify. A reviewer who wants the claimed name will not find it.
4. **The lab screen is not this agent.** The demo page on port 8787 holds the signing key and takes the person from a menu. It exists to show the rules. This example's agent does not behave like that page.
5. **This run does not turn Vault or OpenFGA off.** The example runs one question at a time. It says nothing about volume. When either service does not answer, the gateway refuses the call and writes that refusal on the audit line. `python -m gateway check` prints the same refusal. This script does not stop those services.

## Lab stand-ins

| Piece | In this example | In a real deployment |
|---|---|---|
| Person's token | `agent/mint_person_token.py`, run once in its own container (`idp` in `compose.yml`). It signs with the lab's shared key and prints one token | The identity provider signs it. Set `IDP_ISSUER`. The gateway checks issuer, audience, expiry, and signature. HMAC and `alg: none` are refused |
| Choosing the person | `run.sh` picks Alice and Bob by name | The person logs in. The agent receives their token |
| Workload identity | A real SPIRE server and agent, registered by Unix uid in `scripts/bootstrap.sh` | A SPIFFE JWT, or a projected Kubernetes service-account token with `WORKLOAD_ISSUER` set |
| Database login | A real Vault database role, created and revoked per query | Your Vault and your database |
| The "legacy" agent | A script reading the lab database login from `.env` | Your current agent, if it has this problem |

## Files

| File | What it is |
|---|---|
| `run.sh` | Runs the scenes, checks each outcome, exits 0 or 1 |
| `compose.yml` | Added on top of the root `docker-compose.yml`. Defines `agent` (uid 1001, so SPIRE names it `ap-agent`, no env file, no state mount), `legacy`, and `idp` |
| `agent/agent.py` | The zero-secret agent. Standard library only. Exit 0 answered, 3 refused, 2 broken |
| `agent/scan.py` | The scan. It never prints a value, only where it found one |
| `agent/mint_person_token.py` | The identity stand-in |
| `legacy/legacy_agent.py`, `legacy/.env` | The "before" |

The example does not need any change to the rules or the connectors. One change to the gateway came out of it: `gateway/app.py`, in `_exchange`, now writes an audit line when the exchange is refused because the person's token or the workload token does not verify. Before, those two refusals were returned to the caller and not logged. The gateway container reads `gateway/` from the host, so a running lab needs `docker compose restart gateway` to pick that up. A fresh `./scripts/bootstrap.sh` does it for you.

## Try it on your own agent

1. Give your agent's process its own Unix user, or a Kubernetes service account, and register that identity in SPIRE.
2. Replace the database call with the three calls in `agent/agent.py`: fetch a workload token, call `/oauth/token`, call `/mcp`.
3. Describe each query as a connector file, as in `connectors/invoice.yaml`, and each rule as a rule file. [A new kind of row](../../docs/ARTICLES.md#entity) and [Vehicle, step by step](../../docs/NEW_MODEL.md#vehicle-step-by-step) show how.
4. Run the same scan against your agent's container. If it finds something, that is your list.

## Troubleshooting

- `The lab is not running`: run `./scripts/bootstrap.sh` first.
- `Port 8211 is already published`: another Vault is using the port. Stop it, then bootstrap again.
- Scene 2 fails with a SPIRE message: the agent identity is registered by uid in bootstrap. If you changed the uid in `compose.yml`, register it too.
- The model scene says the model did not answer: start Ollama and pull `qwen2.5:7b`, or leave the scene out.
- `docker compose` says the image `syndic` is missing: bootstrap builds it.

## Related

[Syndic in five minutes](../../docs/SECURITY_OVERVIEW.md) is the same story for a reviewer. [Demo](../../docs/DEMO.md) is the lab. [Product](../../docs/PRODUCT.md) says what ships and what a customer replaces.
