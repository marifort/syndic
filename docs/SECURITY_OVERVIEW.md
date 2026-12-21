# Syndic in five minutes, for a security reviewer

This page is for the person who has to say yes or no to an AI agent that reads internal data. It says what Syndic does, what you can check yourself, and what the checks do not show.

## The problem it answers

The first version of most agents has a database password or an API key in its `.env` file or its MCP configuration. That login does not expire. Anything that can read the agent's files or environment has it, and a prompt-injected agent can be steered to use it. The database sees one shared account, so nobody can say which person a query was for.

Syndic puts a gateway between the agent and the data. The agent does not hold the login. It cannot write SQL. It asks the gateway for a named tool, and the gateway decides.

## How a call goes

1. **The agent proves which program it is.** In the lab, SPIRE gives it a workload token that lasts two minutes. A deployment can present a projected Kubernetes service-account token instead. HMAC and `alg: none` are refused.
2. **The agent carries the person's token.** The identity provider issued it. The agent did not sign it. The lab checks an HMAC assertion. A deployment checks the issuer's published keys. `alg: none` and HMAC are refused on that path.
3. **The gateway exchanges the two** (OAuth token exchange, RFC 8693) for a two-minute token that names the person and the program. A second program may exchange that token again. The person stays the subject. The new actor is nested in `act`. The chain stops at two hops.
4. **OpenFGA decides.** May this person use this tool? May this program act for people? Both must be yes. A planner agent in the lab may enter and may not call a ledger tool.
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
| Adversarial boundary checks | `python -m unittest discover -s tests -v` (42 tests in CI, including 12 adversarial checks in [`tests/test_edge_cases.py`](../tests/test_edge_cases.py) and the approval, replay, and chain checks in [`tests/test_approval_chain.py`](../tests/test_approval_chain.py)) |

## Adversarial checks

[`tests/test_edge_cases.py`](../tests/test_edge_cases.py) runs on every push and pull request alongside [`tests/test_review.py`](../tests/test_review.py), [`tests/test_audit_login.py`](../tests/test_audit_login.py), and [`tests/test_approval_chain.py`](../tests/test_approval_chain.py) (`python -m unittest discover -s tests -v`, 42 tests total). It checks four boundaries:

- **Identity and delegation.** Cross-workload OBO token replay (confused deputy), RS256-to-HS256 algorithm confusion with a public PEM key, a person-token reader still refusing an already exchanged token, a second hop that nests the prior actor, a third hop refused, `sub` and `groups` smuggling (including Cyrillic homoglyphs and path/SQL characters), a same-actor hop refused, cross-trust-domain SPIFFE SVIDs, and malformed Kubernetes service-account subjects.
- **Write approval and replay.** Approval binds the person, the actor, the tool, the field digest, and the token id. Changed fields, a reused approval, a denied approval, an expired approval, and a second use of the same write token are refused.
- **Signed audit chain.** An unsigned line appended after signing has started, a deleted middle line, swapped lines, and verification against the wrong public key.
- **Query and write filters.** Filtering on `decide` columns (`vendor_status`, `po_id`, `po_remaining`), SQL/type/`NaN`/`Infinity` smuggling and oversized filter lists in `where`, escaping `LIKE` wildcards (`%`, `_`, `\`) and quotes, and hostile write payloads.
- **Mid-call failure.** A database error after Vault has minted a dynamic role still revokes the lease, records the role name, and writes a signed audit line — including when the revoke call itself fails.

## What the checks do not show

Read this before you quote a result.

- **A scan is not a proof of absence.** It looks at environment and files. It cannot see process memory or other containers.
- **The claim is about the agent, not the whole system.** The agent holds no long-lived credential for the target system. Its credentials are the two-minute workload token and the two-minute delegated token. The gateway is the trusted part and it holds keys.
- **The lab uses stand-ins.** The person's token is HMAC, Vault runs in dev mode, and the person menu is not a login. The delegated token is signed by a key the gateway holds, and `GET /oauth/jwks` is the public key. On 18 Dec 2026 the laptop review also exchanged a token whose keys were served inside the gateway container, and it refused HMAC and `alg: none` while that issuer was set. On 19 Dec 2026 this laptop exchanged one Microsoft Entra access token. On 20 Dec 2026 this laptop exchanged one Okta access token. The lab page still signs HMAC. The service-account token has not been presented by a Kubernetes cluster. [Product](./PRODUCT.md#where-this-stands) is the full account. [Product](./PRODUCT.md#replacing-the-lab) says, for each stand-in, what a deployment replaces it with. [The example](../examples/zero-secret-mcp/README.md#what-this-does-not-prove) lists the same limits.
- **The audit file is signed.** The gateway appends one JSON line per decision. The line is signed, and it holds a hash of the line before it. `GET /audit/jwks` is the public key. A deployment should still ship the lines to a store that only appends. [Syndic fittings](https://github.com/marifort/syndic-fittings) can sign a second copy. [Product](./PRODUCT.md#replacing-the-lab) has the detail.
- **Some refusals have an empty field on purpose.** A forged person token is logged with no subject, and a workload token SPIRE did not issue is logged with no actor. The log does not record a name it could not verify.

## Who owns what

The gateway defines what an agent may do. The agent decides what to ask for, inside that. A prompt is the agent developer's and is not a control. The control a reviewer cares about is that the person who proposes a change is not the person who publishes it. [Who defines what](./OWNERSHIP.md) names the roles, and lists every setting with who changes it.

## Where to go next

| You want | Read |
|----------|------|
| The product and what ships | [Product](./PRODUCT.md) |
| The same call, with what is sent and returned | [Plain English](./PLAIN_ENGLISH.md) |
| The example you can run | [Zero-secret MCP](../examples/zero-secret-mcp/README.md) |
| The operator check | [Check](./CHECK.md) |
