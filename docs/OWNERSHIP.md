# Who defines what

This page answers two questions about every setting in a deployment. Does it live in the agent, or in the gateway? And which person is allowed to change it?

The short answer to the first: the gateway defines what an agent may do. The agent decides what to ask for, inside that. The answer to the second depends on the company, so this page names the roles as a model and then says what the lab does today. [Product](./PRODUCT.md#who-uses-it) lists the roles the lab shows. [Plain English](./PLAIN_ENGLISH.md) is the call itself. [Adding a model](./NEW_MODEL.md) is the steps for a new kind of row.

## Why the definitions sit in the gateway

- The agent is the part most likely to be misled. Text in a document or a message can steer a model. Whatever the agent is allowed to define, an attacker may be able to define.
- The agent changes often, with fast releases. Access to data should change slowly, and with a second person. A definition in the agent follows the fast cycle.
- An auditor needs one place to read what is possible. If every agent carries its own tool list, nobody can answer what any agent can do to the ledger.
- The database login is lent to the gateway, for one query. The query that login may run has to be the gateway's, or the gateway would run somebody else's SQL.

This is also how MCP is shaped. The server owns the tool list, the tool names, and the input schemas. The client asks `tools/list` and calls what it is shown. Syndic is an MCP server with a small, fixed set of tools.

None of this means every internal prototype needs a gate. It is what a security reviewer asks for when they need to see everything an agent can read or write, in one place, and need to stop someone from quietly widening it.

## What the agent decides, and what it cannot

| The agent, and the model it calls | The gateway |
|-----------------------------------|-------------|
| Which tool to call, from the list `tools/list` returns | Which tools exist, and which person and program may call each one |
| The filter values, such as a vendor name or an amount | Which columns a filter may name, which comparisons each column takes, and at most eight filters |
| The wording of the prompt it sends to its model | The `SELECT`, the database login, and the revoke before the answer |
| The sentence the clerk reads | `payable`, the clause, and the reasons. The model does not set them |
| Whether to call at all | The decision line in the audit file |

The agent holds the person's exchanged token and its own workload token. The model server holds neither. The model never writes SQL and never sets `payable`.

## What `tools/list` tells the agent

For a match tool, `tools/list` publishes the filter as a schema drawn from the connector file. There is one entry for each identifying column: its name, the comparisons it takes, and the type of the value. This is `match_product`:

```json
{"type": "array", "maxItems": 8, "items": {"oneOf": [{
  "type": "object",
  "properties": {
    "column": {"const": "name"},
    "op": {"enum": ["eq", "contains"]},
    "value": {"type": "string"}
  },
  "required": ["column", "op", "value"],
  "additionalProperties": false
}]}}
```

A number column lists only `eq` and a number value. A column that decides the answer is not listed. The description of the tool names each column and its type.

An agent can build its prompt for the model from that list alone, with no access to the connector files. The schema says what the gateway will accept. It is not the check. The gateway evaluates every filter again in `compile_query`, so an agent that ignores the schema is refused and not obeyed.

## A prompt is not a control

The lab's agent keeps two prompts in `gateway/web.py`. One asks the model to name rows, as a `where` list. One asks it to write a sentence per headline, and it contains lines such as "Do not state a compensation figure."

The first is a request that helps the model produce a filter the gateway will accept. The second is a request about tone. Neither protects anything. A model can ignore either. What protects the payroll memo is that `corpus:payroll` has no reader tuple, so the gateway never opens it. What protects `payable` is that the gateway sets it from the rule and the ledger row.

Treat a prompt as the agent developer's to write and change. The gateway does not depend on it. This is why a prompt change needs no approval from the gateway side.

The write side differs in one way. The prompt for `record_invoice` is built from the `write` block of the connector file: the columns, the hints, and the examples. The data owner writes the block. The agent turns it into a prompt.

## The roles

A model, not a law. A company with three people will have one person in several of these.

| Role | Owns | In the lab |
|------|------|------------|
| Platform or security | The gateway: where it runs, its workload identity, its connection to Vault, monitoring, and who may change what | The gateway process, the SPIRE and Vault setup, `conf/real/` |
| Data owner | What a tool may read or write: the `SELECT` or `INSERT`, the identifying columns, and the database role's rights | `connectors/*.yaml`, `policies/`, `db/migrations/` |
| Business process owner | The decision rule and its wording: when an invoice is payable, when a receipt is accepted | `rules/*.yaml` and its fixtures. The menu id is `controller` |
| Directory or identity team | Who exists, which groups, which programs may act for people | OpenFGA tuples and the identity provider. In the lab, `policy/users.yaml` and `policy/tuples.yaml`. The menu id is `openfga` |
| Auditor | The decision log, and approval to publish a change | The menu id is `auditor` |
| Agent developer | The agent: its prompt, its model, its calls. They use tools and do not define them | The demo page, `python -m gateway demo` |
| Clerk | Asks the question | Alice |

The control a reviewer cares about is that the person who proposes a change is not the person who publishes it.

## Every setting, and who changes it

| Setting | Where it lives | Who defines it | Who approves a change | In the lab |
|---------|----------------|----------------|-----------------------|------------|
| Tool name, and which connector it reads | `rules/<id>.yaml`: `tool`, `record` | Business process owner | A second person publishes | The controller submits. The auditor publishes |
| Rule conditions, hit policy, decision table, reasons, headlines | `rules/<id>.yaml` | Business process owner | A second person publishes | Same. The fixtures must pass. The version must rise |
| Identifying columns, and the columns that decide | `connectors/<name>.yaml`: `identify`, `decide` | Data owner | Customer's change process | The controller saves on the Connectors tab. There is no second person, and Save reloads the gateway |
| The `SELECT`, or the `INSERT` and its checks | `connectors/<name>.yaml` | Data owner | Customer's change process | Same |
| The database role's rights | `policies/*.hcl`, `db/migrations/` | Data owner, with platform | Customer's change process | A script writes the files. The table and the role stay outside the screens |
| Who may call which tool | OpenFGA tuples, including who may exchange a token on `tool:console` | Directory or identity team | Customer's directory process | The directory editor submits and publishes. The reference checks run first |
| Who the person is, and their groups | The identity provider | Directory or identity team | The provider's own process | A shared HMAC secret and a menu. A deployment sets `IDP_ISSUER` and leaves the HMAC key unset |
| Which program the agent is | SPIRE registration, or a projected service-account token | Platform or security | Customer's workload process | A Unix user id. `WORKLOAD_ISSUER` accepts the service-account token beside the SPIFFE JWT |
| Lifetime of the token and of the database login | The token exchange, and the Vault role | Platform or security | Customer's change process | Two minutes each |
| Whether the exchanged token is bound to a DPoP key | `BIND_DPOP` on the gateway and the agent | Platform or security | Customer's change process | Default on. `./scripts/bind-dpop.sh on` or `off` |
| The prompt for the model | The agent | Agent developer | The agent's own release process. The gateway does not depend on it | Constants in `gateway/web.py` |
| The decision log | `AUDIT_PATH` | Written by the gateway | Read by the auditor | `list_decisions`, and the Decisions tab |

## What the lab does differently from a deployment

- **The Connectors tab has no second person.** A connector holds SQL, which is the data owner's. In a deployment, connector files should arrive through the customer's own change process, such as a pull request, review, and deploy, and the gateway should mount them read-only. In the lab the policy process can write them.
- **Tuples have no separate publisher.** The directory editor submits and publishes. A tuple list has to pass the reference checks first, which stops a change that flips Alice, Bob, the auditor, or the two programs, but it is not the same as a second person.
- **The person menu is not a login.** Until the customer's login sits in front of the policy process, "a second person approves" is a workflow, not an enforced control. [Product](./PRODUCT.md#replacing-the-lab) says how their login replaces the menu. [Future steps](./PRODUCT.md#future-steps) names that login with the other three product steps.
- **The lab's agent has no connector file either, for the filter.** The demo page builds its filter prompt from `tools/list`, the same list a customer's agent gets. It still reads the rule files for headlines and buttons, and the `write` block of a connector for the Record screen. A customer's agent has neither, and writes its own wording.
