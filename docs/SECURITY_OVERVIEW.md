# Syndic in five minutes, for a security reviewer

This page is for the person who has to say yes or no to an AI agent that reads internal data. It says what Syndic does, what you can check yourself, and what the checks do not show.

## The problem it answers

The first version of most agents has a database password or an API key in its `.env` file or its MCP configuration. That login does not expire. Anything that can read the agent's files or environment has it, and a prompt-injected agent can be steered to use it. The database sees one shared account, so nobody can say which person a query was for.

Syndic puts a gateway between the agent and the data. The agent does not hold the login. It cannot write SQL. It asks the gateway for a named tool, and the gateway decides.

## How a call goes

1. **The agent proves which program it is.** In the lab, SPIRE gives it a workload token that lasts two minutes. A deployment can present a projected Kubernetes service-account token instead. HMAC and `alg: none` are refused.
2. **The agent carries the person's token.** The identity provider issued it. The agent did not sign it. The lab checks an HMAC assertion. A deployment checks the issuer's published keys. `alg: none` and HMAC are refused on that path.
3. **The gateway exchanges the two** (OAuth 2.0 Token Exchange, RFC 8693) for a two-minute token that names the person and the program. RFC 8693 is the standard for taking tokens a caller already holds and issuing a new token for the next door. Here `subject_token` is the person, `actor_token` is the program, and the new token keeps the person as `sub` and the program as `act`. The person's original token stops at this door. This call is the front door, `POST /oauth/token`. The later tool calls are the resource door, `POST /mcp`. Default lab sets `BIND_DPOP` on. The caller sends a DPoP proof at exchange and again on each tool call. The gateway writes the key thumbprint into `cnf.jkt`. A copied token without that private key does not open `POST /mcp`. `./scripts/bind-dpop.sh off` leaves a bearer token. OpenFGA first checks `tool:console`: the person has to be an `asker`, and the program has to be an `executor`. A pass is that token. A fail is HTTP 400, with no tool token and no model call. A second program may exchange that token again. The person stays the subject. The new actor is nested in `act`. The chain stops at two hops. [Plain English](./PLAIN_ENGLISH.md#rfc-8693-the-token-exchange) walks the same exchange, including when each door is used.
4. **OpenFGA decides again on the named tool.** May this person use this tool? May this program act for people? Both must be yes. Entering `tool:console` does not grant a later tool. A planner agent in the lab may enter and may not call a ledger tool. The auditor may enter and may read the decision log.
5. **The agent calls a named tool.** It sends filter values, never SQL. A write waits. The gateway returns the coerced fields and an approval id. The person approves or denies those exact fields. The model cannot approve.
6. **The gateway gets a database login from Vault** for that one query or that one approved write. The query is a fixed `SELECT` in a connector file. The login can do only what its database role was granted. The gateway revokes it before it returns the answer. The write token id is single use.
7. **A published rule decides the answer**, for example whether an invoice can be paid. The model writes the sentence. It does not set the flag.
8. **The gateway writes down** who asked, which program called, which rule and clause applied, and what the ledger said.

[Product](./PRODUCT.md#how-one-question-moves) draws the same path as a sequence diagram.

## What you can check yourself

| You want to know | Where to look |
|------------------|---------------|
| The agent holds no long-lived login | Run `examples/zero-secret-mcp/run.sh`, or run its `scan.py` against your own agent's container. It reports where it finds a known secret by path, never the value |
| The login is gone after the call | The example reads the role name from `.state/last_role.txt` and asks Postgres. It finds zero rows |
| Every tool the agent can use | `tools/list`, and the connector files in `connectors/`. One `SELECT` each, with the columns a caller may filter on |
| Which database rights a tool has | `policies/*.hcl` for Vault and the `GRANT` lines in `db/migrations/` |
| Who may use which tool | The OpenFGA tuples. In the lab, `policy/tuples.yaml` |
| What was decided and why | The gateway's audit file, and the `list_decisions` tool. It records allowed calls, OpenFGA refusals, and refused sign-ins, including a forged person token and an unregistered workload |
| That each leg works on your own services | `python -m gateway check`. A pass mints the role, runs the query, stamps the session with the person, and shows the role absent from `pg_roles`. [Check](./CHECK.md) is the full account |
| Vault or OpenFGA is down | The call is refused. The audit line says `Vault is unavailable. The call is refused.` or the OpenFGA sentence. `python -m gateway check` prints the same refusal. `GET /health` stays up |
| A write waits for a person | On Record, submit a sentence. The row is not written until Approve. Deny leaves the ledger unchanged. Replay this write is refused |
| A second agent in the chain | On Ask, tick **Ask through the planner agent**. The answer names planner-agent then ap-agent. The planner cannot call `match_invoice` itself |
| A copied token without the key | With `BIND_DPOP` on, Ask sends a DPoP proof. Run `examples/dpop-mcp/run.sh`. An exchange with no proof is refused. A bound token presented with a proof from a different key is refused, so a copied token without the key does not open `POST /mcp`. `./scripts/bind-dpop.sh off` leaves a bearer token |
| Adversarial boundary checks | `python -m unittest discover -s tests -v` (46 tests in CI, including 12 adversarial checks in [`tests/test_edge_cases.py`](../tests/test_edge_cases.py) and the approval, replay, and chain checks in [`tests/test_approval_chain.py`](../tests/test_approval_chain.py)) |

## Adversarial checks

[`tests/test_edge_cases.py`](../tests/test_edge_cases.py) runs on every push and pull request alongside [`tests/test_review.py`](../tests/test_review.py), [`tests/test_audit_login.py`](../tests/test_audit_login.py), and [`tests/test_approval_chain.py`](../tests/test_approval_chain.py) (`python -m unittest discover -s tests -v`, 46 tests total). It checks these boundaries:

- **Identity and delegation.** Cross-workload OBO token replay (confused deputy), RS256-to-HS256 algorithm confusion with a public PEM key, a person-token reader still refusing an already exchanged token, a second hop that nests the prior actor, a third hop refused, `sub` and `groups` smuggling (including Cyrillic homoglyphs and path/SQL characters), a same-actor hop refused, cross-trust-domain SPIFFE SVIDs, and malformed Kubernetes service-account subjects.
- **Write approval and replay.** Approval binds the person, the actor, the tool, the field digest, and the token id. Changed fields, a reused approval, a denied approval, an expired approval, and a second use of the same write token are refused.
- **Signed audit chain.** An unsigned line appended after signing has started, a deleted middle line, swapped lines, and verification against the wrong public key.
- **Query and write filters.** Filtering on `decide` columns (`vendor_status`, `po_id`, `po_remaining`), SQL/type/`NaN`/`Infinity` smuggling and oversized filter lists in `where`, escaping `LIKE` wildcards (`%`, `_`, `\`) and quotes, and hostile write payloads.
- **Mid-call failure.** A database error after Vault has minted a dynamic role still revokes the lease, records the role name, and writes a signed audit line — including when the revoke call itself fails.

## The new checks

[`tests/test_approval_chain.py`](../tests/test_approval_chain.py) is the suite for the three controls added on 21 Dec 2026. `python3.11 -m unittest tests.test_approval_chain -v` runs these ten. The full `python -m unittest discover -s tests -v` is 46 tests.

| Test | What it refuses, or what it keeps |
|------|-----------------------------------|
| `test_second_hop_nests_the_prior_actor` | A planner token exchanged again by the AP agent. `sub` stays the person. The actor chain is the AP agent, then the planner. The new token has a `jti` |
| `test_person_reader_still_refuses_an_exchanged_token` | An exchanged token presented as the person's assertion. The reason is `token has already been exchanged` |
| `test_same_actor_cannot_hop_again` | The AP agent exchanging its own token. The reason is `actor is already in the delegation chain` |
| `test_third_hop_is_refused` | A notes-bot hop after planner then AP agent. The reason is `delegation depth exceeded` |
| `test_approval_binds_person_actor_tool_fields_and_token` | The first take matches the digest. The second take is `approval was already used` |
| `test_changed_fields_or_token_are_refused` | Amount 641 is `approval does not match these fields`. A different `jti` is `approval does not match this token` |
| `test_deny_and_expiry` | After deny, take is `approval was denied` |
| `test_expired_approval_is_refused` | An approval whose expiry is already past is `approval expired` |
| `test_write_jti_is_single_use` | The second `consume_write` of the same id is `this write token was already used`. A different id is accepted |
| `test_decimal_amount_is_stored` | Amount `Decimal("210")` round-trips through the approval file and still matches the digest |

The older twelve checks in [`tests/test_edge_cases.py`](../tests/test_edge_cases.py) still run beside these. A write that smuggles a boolean, a negative, `NaN`, or a SQL string is still refused by `test_write_coerce_refuses_booleans_negatives_nan_and_sql_strings` before an approval is opened.

## What this laptop verified

On 21 Dec 2026, after `./scripts/bootstrap.sh`, this laptop ran the 42 tests and then the lab page at http://127.0.0.1:8787.

| Check | What came back |
|-------|----------------|
| Ask, Northwind 9800, checkbox off | `Pay invoice 4411`, `payable` true, `Asked by alice through the AP agent` |
| The same question, checkbox on | The same headline. `Asked by alice through the planner agent, then the AP agent`. The gateway log was `planner-agent` and then `planner-agent -> ap-agent` |
| Record invoice 4418, then Deny | Pending fields, credential `Not minted. Waiting for approval.` After Deny, `The person denied this write`. `SELECT` for id 4418 returned zero rows |
| Record invoice 4416, then Approve | Pending first, with no row. After Approve, `Invoice 4416 recorded`, amount 640, purchase order 900. Postgres had one such row |
| Replay this write on 4416 | `this write token was already used`. The row count stayed 1 |
| Bob, same pay question | `No tool token`, `payable` `not reached` |
| Auditor, Decisions | The log loaded. Bob's refusal was a row |
| Auditor, Policy | The published rules were still on the page, including `ap.pay` version 2 |

The lines those calls printed are in [Step by step: Ask through the planner agent](./STEP_BY_STEP.md#ask-through-the-planner-agent) and [Step by step: Record an invoice](./STEP_BY_STEP.md#record-an-invoice). The same calls, without the browser, are in [Demo: Ask](./DEMO.md#ask) and [Demo: Record](./DEMO.md#record).

## What the checks do not show

Read this before you quote a result.

- **A scan is not a proof of absence.** It looks at environment and files. It cannot see process memory or other containers.
- **The claim is about the agent, not the whole system.** The agent holds no long-lived credential for the target system. Its credentials are the two-minute workload token and the two-minute delegated token. The gateway is the trusted part and it holds keys.
- **The lab uses stand-ins.** The person's token is HMAC, Vault runs in dev mode, and the person menu is not a login. The delegated token is signed by a key the gateway holds, and `GET /oauth/jwks` is the public key. On 18 Dec 2026 the laptop review also exchanged a token whose keys were served inside the gateway container, and it refused HMAC and `alg: none` while that issuer was set. On 19 Dec 2026 this laptop exchanged one Microsoft Entra access token. On 20 Dec 2026 this laptop exchanged one Okta access token. The lab page still signs HMAC. The service-account token has not been presented by a Kubernetes cluster. [Product](./PRODUCT.md#where-this-stands) is the full account. [Product](./PRODUCT.md#replacing-the-lab) says, for each stand-in, what a deployment replaces it with. [The example](../examples/zero-secret-mcp/README.md#what-this-does-not-prove) lists the same limits.
- **A copied token without the key does not open `POST /mcp`.** Default lab sets `BIND_DPOP` on. The exchanged token is bound to the caller's DPoP key. `./scripts/bind-dpop.sh off` leaves a bearer token. A stolen token string, presented without a proof from that key, is refused. If malware sits inside the agent process, it can still use the private key that process holds. There is no mTLS binding. A write is tighter still: the token id is single use.
- **A write approval is a second call from the same agent program.** The gateway binds the approval to the person, the program, the tool, the fields, and the token. It still cannot tell a person's click from that program sending the approval id. Tying the click to the person needs a second proof from the identity provider. That is not in this image. The future step is a real Entra or Okta challenge on Approve. [Product](./PRODUCT.md#future-steps) lists that step with the Rules login, the live Kubernetes run, and the directory join.
- **The audit file is signed.** The gateway appends one JSON line per decision. The line is signed, and it holds a hash of the line before it. `GET /audit/jwks` is the public key. A deployment should still ship the lines to a store that only appends. [Syndic fittings](https://github.com/marifort/syndic-fittings) can sign a second copy. [Product](./PRODUCT.md#replacing-the-lab) has the detail.
- **Some refusals have an empty field on purpose.** A forged person token is logged with no subject, and a workload token SPIRE did not issue is logged with no actor. The log does not record a name it could not verify.

## Who owns what

The gateway defines what an agent may do. The agent decides what to ask for, inside that. A prompt is the agent developer's and is not a control. The control a reviewer cares about is that the person who proposes a change is not the person who publishes it. [Who defines what](./OWNERSHIP.md) names the roles, and lists every setting with who changes it.

## Where to go next

| You want | Read |
|----------|------|
| The product and what ships | [Product](./PRODUCT.md) |
| The four product steps still open | [Future steps](./PRODUCT.md#future-steps) |
| Which of those a free Entra or Okta license can prove | [Free Entra and Okta licenses](./PRODUCT.md#free-entra-and-okta-licenses) |
| The same call, with what is sent and returned | [Plain English](./PLAIN_ENGLISH.md) |
| The example you can run | [Zero-secret MCP](../examples/zero-secret-mcp/README.md) |
| The operator check | [Check](./CHECK.md) |
