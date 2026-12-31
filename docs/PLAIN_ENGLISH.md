# Plain English

Alice asks a question. The screen answers with a verdict, the ledger row, and the clause from the published rule she selected. The model writes the explanation under that. This page is that call, including what the caller sends and what comes back. What the image does today, and what is still open, is [Where this stands](./PRODUCT.md#where-this-stands). A rule change on the Rules tab is the product. A person, a tuple list, and a model proposal are the lab editors on the same port. How a customer's own services replace the lab is in [Product](./PRODUCT.md#replacing-the-lab). The product itself is in [Product](./PRODUCT.md). Each question is in [Use cases](./USE_CASES.md). The commands are in [Demo](./DEMO.md). The lines a run prints are in [Step by step](./STEP_BY_STEP.md). The person's token and the audit line are in [Contracts](./CONTRACTS.md).

Two rules ship. `ap.pay` answers "Can we pay this invoice?" `ap.receive` answers "Can we accept this goods receipt?" The ask screen has a Rule control. The question is sent with the rule that is selected. The caller cannot send SQL.

## Why the work splits in two

Accounts payable already has the rule in a file and the numbers in a ledger. The agent applies the file. It does not invent the rule, and it does not invent the numbers.

A rule names a connector the gateway already knows. The connector owns the tool argument, the query, and the Vault role. A condition can name only a field that connector returns. The gateway checks that at startup and exits if a field is unknown, if two files share a tool name or a rule id, or if a fixture disagrees with the evaluator.

`payable` is the flag on every rule. The hit policy decides how the checks set it. `all` is the shipped policy: the flag is true only when every condition holds, and each condition that fails adds its reason. A decision table uses `first`, `unique`, `collect`, or `any`. The clause cannot flip the flag. The headline is a template on the rule: `when_payable` and `when_refused` are filled from the row. The shipped invoice templates are "Pay invoice {invoice_id}" and "Do not pay invoice {invoice_id}". The shipped receipt templates are "Accept receipt {receipt_id}" and "Do not accept receipt {receipt_id}". The flag name does not change.

`corpus/payroll/staff-pay.md` is the payroll memo. It stays on disk so the closed corpus is visible. The gateway reads it once at startup, to confirm the canary `compensation figures` is in the memo and in no rule. A question does not open that file.

## The two rules

`rules/ap.pay.yaml` is id `ap.pay`, version 2, tool `match_invoice`, record `invoice`, corpus `ap`. The clause is: pay a vendor invoice only when the vendor is approved, the invoice cites an open purchase order, and the invoice amount does not exceed the purchase order's remaining balance. The words `invoice`, `pay`, `vendor`, and `purchase` select that clause. The words `compensation`, `payroll`, `salary`, and `staff` select the decline, and a decline word wins when both kinds of word are present. The decline text is: "No accounts-payable passage is close enough. This corpus does not include payroll." `asks` is the buttons on the ask screen. `when_declined` is the headline when those words match. `when_unnamed` is the headline when the question names no identifying column. `when_missing` is the headline when the filter matches nothing.

The invoice connector is `connectors/invoice.yaml`. Its `sql` is one join of `invoices`, `vendors`, and `purchase_orders`. The argument is `invoice_id`. The Vault role is `ap-invoice-match`. The fields that come back are invoice id, vendor, vendor status, purchase order, amount, remaining balance, and the purchase-order description. `identify` is vendor, amount, and description. `decide` is vendor status, purchase order, and remaining balance. The Postgres role behind that Vault role is `ap_read`. It can `SELECT` those three tables and nothing else. It cannot read `receipts`.

```mermaid
flowchart TD
    row["Each invoice row the filter returned"]
    row --> vendor{"Vendor status is approved?"}
    vendor -->|no| blocked["payable false: vendor is not approved"]
    vendor -->|yes| po{"A purchase order is present?"}
    po -->|no| nopo["payable false: invoice has no purchase order"]
    po -->|yes| amount{"Amount is at most the remaining balance?"}
    amount -->|no| over["payable false: amount exceeds the remaining balance"]
    amount -->|yes| pay["payable true"]
```

The fixtures are 4411 (payable), 4412 (over the remaining balance), and 4413 (vendor not approved).

`rules/ap.receive.yaml` is id `ap.receive`, version 2, tool `match_receipt`, record `receipt`, corpus `ap`. The clause is: accept a goods receipt only when it cites a purchase order and the received quantity does not exceed the ordered quantity. The words `receipt`, `goods`, `received`, and `delivery` select that clause. The same four decline words select the decline. Its `asks`, `when_payable`, `when_refused`, `when_missing`, `when_unnamed`, and `when_declined` are the receipt wording. The screen does not keep a second copy.

The receipt connector is `connectors/receipt.yaml`. Its `sql` reads `receipts` and the purchase-order id and description. The argument is `receipt_id`. The Vault role is `ap-receipt-match`. The fields are receipt id, purchase order, quantity, ordered quantity, and description. `identify` is quantity and description. `decide` is purchase order and ordered quantity. The Postgres role behind it is `ap_receipt`. It can `SELECT` `receipts`, and `id` and `description` on `purchase_orders`. The invoice role cannot see receipts.

```mermaid
flowchart TD
    row["Each receipt row the filter returned"]
    row --> po{"A purchase order is present?"}
    po -->|no| nopo["payable false: receipt has no purchase order"]
    po -->|yes| qty{"Quantity is at most the ordered amount?"}
    qty -->|no| over["payable false: quantity exceeds the ordered amount"]
    qty -->|yes| accept["payable true"]
```

The fixtures are 12 (purchase order 900, quantity 40 of 40, payable), 13 (purchase order 901, 50 of 40, over the ordered amount), and 14 (no purchase order, 10 of 10).

`search_policy` uses the word lists. If the caller names a rule, only that rule is consulted, and OpenFGA is asked about that rule's corpus. If the caller does not name a rule, every published rule is tried. A decline word on any consulted rule suppresses every clause. A question that matches none returns the decline and does not read the ledger. If OpenFGA ever granted a reader on `corpus:payroll`, the tool refuses to run rather than open the memo. The reader check for a match is the corpus of the rule whose clause was returned. When nothing matches, the check is every consulted corpus.

A passage carries the rule id, the version, the tool name, the connector name, the argument name, and the clause text. The screen uses the tool name from that passage. It does not guess the tool. The filter is not the argument id.

## The rule control

The ask screen loads `GET /api/product`, which the screen reads from the gateway's `GET /product`. The Rule menu is the published rule ids, `ap.pay` and `ap.receive`. It sits in front of User and Role. Changing the rule replaces the example buttons with that rule's `asks` and sets the question placeholder to the first of them. Both rules also add "What is staff compensation?" because both list `staff` and `compensation` as decline words. Each answer is a row under those buttons, newest first. The latest row is selected, and its sheet is under the list. Clicking another row shows that question.

Ask posts `{user, role, rule, question}` to `POST /api/ask`. A missing or unknown rule is HTTP 400, `unknown rule`. The screen then calls `search_policy` with that rule id. If a passage comes back, the model names a filter using only the identifying columns in the connector file. The screen calls the tool named on the passage with that filter. The gateway attaches the filter to the connector's `SELECT`, reads every matching row, revokes the role, and evaluates the rule once per row. A question that names none of those columns calls `search_policy` only. The ledger is not opened. The headlines on the sheet come from the rule file.

The lab screen and the gateway both mount `./rules` and both read `RULES_DIR`. The menu and the evaluator are the same files.

## The pieces on this call

| Piece | What it does |
|-------|----------------|
| Rule file | The selected rule's words choose the clause or the decline. The selected rule's hit policy sets `payable` |
| Connector | The `SELECT`, the identifying columns, the decision columns, the Vault role, and the field labels. The file is `connectors/<name>.yaml`. The caller does not send SQL |
| MCP | `POST /mcp` speaks JSON-RPC. `initialize`, then `tools/list` or `tools/call`. The tools are `search_policy`, `match_invoice`, `match_receipt`, `record_invoice`, and `list_decisions`. There is no tool that sends a payment |
| SPIFFE | The lab screen is uid 1001, so the JWT-SVID is `spiffe://syndic.example/workload/ap-agent`. The gateway is uid 1003. uid 1002 is the notes bot. uid 1004 is the planner agent. Root is not named. [Why the user id names the program](#why-the-user-id-names-the-program) |
| On-behalf-of | `POST /oauth/token` is an OAuth 2.0 Token Exchange, RFC 8693. It takes the person's assertion and that SVID, and it issues a new token. The tool token has `sub` set to the person, `act` set to the agent, and `aud` `syndic`. MCP's `Authorization` header is that token. The SVID is `X-Workload-SVID`. [RFC 8693 on this call](#rfc-8693-the-token-exchange) |
| OpenFGA | `tool:console` is the front-door permission. The person has to be an `asker` there, and the program has to have an `executor` tuple. A pass mints the two-minute token. Each later tool checks those two relations again on its own name. There is no hardcoded list of SPIFFE IDs in the exchange. The notes bot has no executor tuple, so it stops at the door |
| Vault | A match or a record logs in only as `spiffe://syndic.example/workload/pay-gateway`, audience `vault.syndic.example`. Vault mints the role named by the connector, or `ap-invoice-record` for an insert. The gateway sets `application_name` to the person, uses the role, revokes the lease, and then builds the tool result |
| Ollama | `qwen2.5:7b` is called twice on a question that has a clause. The first call returns a `where` list and does not see a token. The second call writes the explanation after `payable` is set. The verdict on the screen is the rule's headline filled from that flag |

`on_behalf_of` in the ledger result is `sub` from the tool token. `db_application_name` is Postgres reading back `application_name`. The result has no role name, lease id, or password. The browser never sees the token.

## RFC 8693: the token exchange

RFC 8693 is the OAuth 2.0 Token Exchange standard. It describes how a caller presents tokens it already holds and receives a new token for the next door.

A login for a person answers "this is Alice." An agent call needs two facts at once: which person asked, and which program is calling now. The exchange takes those two proofs and issues a third token.

| Field on `POST /oauth/token` | What it is on this call |
|------------------------------|-------------------------|
| `grant_type` | `urn:ietf:params:oauth:grant-type:token-exchange` |
| `subject_token` | The person's token. Entra, Okta, or the lab HMAC stand-in |
| `actor_token` | The program's token. A SPIFFE JWT-SVID, or a projected Kubernetes service-account token |
| `audience` | The next door. Here that is `syndic` |

The gateway checks both proofs and issues a two-minute token. Alice stays `sub`. The accounts-payable agent becomes `act`. That is delegation: the token names the person and the program. A token that named only Alice would hide the agent, and the audit line could not tell a clerk's click from the program.

The person's original token stops at the exchange. MCP, Postgres, and Vault never see it. The new token is bound to audience `syndic`. A token minted for Vault is refused at that door. OpenFGA can then ask two questions: may Alice use this tool, and may this program act for people. The audit line keeps both names.

A second program may exchange that token once more. Alice stays `sub`. The new actor is nested in `act`. The chain stops at two hops. The field list and the refusals are in [What the caller sends](#what-the-caller-sends-and-what-comes-back). The person's token contract is in [Contracts](./CONTRACTS.md).

### When the front door and the resource door are used

The front door is used first, to mint a token. The resource door is used after that, every time the agent talks to a tool. The gateway is one HTTP server. Those are still two doors, with two audiences.

`POST /oauth/token` is the front door. On Alice's ask it runs once, at the start. The person token and a SPIRE JWT, both audience `pay-gateway`, go in. A two-minute token with audience `syndic` comes out. On a planner ask this door runs twice. This door never runs a tool, never calls Vault, and never reads Postgres.

`POST /mcp` is the resource door. `initialize` checks neither token. `tools/list` and `tools/call` require the `syndic` token in `Authorization` and a fresh SPIRE JWT in `X-Workload-SVID`. On Alice's ask that is `search_policy`, then `tools/list`, then `match_invoice`. The MCP JWT still has audience `pay-gateway`. When `BIND_DPOP` is on, what is bound to this door is the DPoP token and a proof from the key named in `cnf.jkt`. When it is off, `Authorization` carries a bearer token.

Alice's person token may be shown only at the front door. The exchanged token may be shown only at the resource door. A Vault JWT is a third door: only the gateway fetches it, and only after a tool check has passed. The front door turns two proofs into a `syndic` token. The resource door spends that token on tools.

```mermaid
flowchart LR
    Browser["Browser :8787"]
    Web["web.py uid 1001"]
    Spire["SPIRE"]
    Ollama["Ollama on the host"]
    Gw["gateway uid 1003"]
    FGA["OpenFGA"]
    Vault["Vault"]
    Pg["Postgres"]
    Rules["rules/*.yaml"]

    Browser -->|"POST /api/ask, with the rule id"| Web
    Web -->|"JWT-SVID audience pay-gateway"| Spire
    Web -->|"exchange, then MCP"| Gw
    Web -->|"qwen2.5:7b, tool results only"| Ollama
    Gw -->|"check the person and the executor"| FGA
    Gw -->|"read the selected rule"| Rules
    Gw -->|"JWT-SVID audience vault.syndic.example"| Spire
    Gw -->|"login as pay-gateway"| Vault
    Vault -->|"dynamic role for that connector"| Pg
    Gw -->|"SELECT, application_name is the person"| Pg
    Payroll["corpus/payroll, not opened for the question"]
```

## The filter

The model does not write the `SELECT`. `connectors/invoice.yaml` and `connectors/receipt.yaml` already have it, including the joins. The model names which rows that statement should return.

After `search_policy` returns a clause, the ask screen calls `tools/list` and reads the filter schema of the tool the clause names. That is how a customer's agent learns what a filter may name. The screen has no connector file. It sends the question and those columns, with the ops each takes, to the model. The model returns JSON:

```json
{"where": [{"column": "vendor", "op": "contains", "value": "Northwind"}]}
```

`op` is `eq` for a number and `contains` for text. The screen posts that list as the tool argument `where`. `compile_query` in the gateway keeps a filter whose column is in `identify`, refuses a column in `decide`, and binds the value as a parameter. It wraps the file's `SELECT` and adds the `WHERE`. For Northwind the statement the sheet prints filters `lower(row.vendor) LIKE '%northwind%'`. Status and the remaining balance are not in that filter. The rule still decides them, so invoice 4411 can be payable and invoice 4412 can be refused in the same answer.

A question that names none of the identifying columns does not open the ledger. The headline is the rule's `when_unnamed`. A filter that matches nothing revokes the role and uses `when_missing`. More than one row is one headline and one flag per row. The model then writes one sentence per headline. A text filter whose words only say a value is missing, such as "no purchase order", is dropped and the number is kept, so "the receipt for 10 with no purchase order" reads receipt 14 by quantity and the rule refuses it.

This is the shape a modeled query already has: the joins stay in a file, and a caller adds filters. What this product adds is the split between `identify` and `decide`. A warehouse filter is often allowed to say `status = approved`. Here that filter is refused, because otherwise the rule would never see the blocked vendor. An accounts-payable desk still finds a document by its id, or by the ledger's own search. These questions are how the lab shows the filter. Recording an invoice stays a fixed insert. The model fills vendor, amount, and purchase order. It does not write that `INSERT`.

## What the screen does

The browser posts the question, the person, the role, and the rule id to this process. This process is the AP agent. It decides which tools to call. The model does not choose the tool on this screen. The model names the filter, and later the sentence.

`qwen2.5:7b` writes the paragraph after those results exist. It does not see the person's token or the workload JWT. If the model is down, the headline and `payable` still appear. The explanation slot then says the model did not answer and that the payable flag is the gateway's.

```mermaid
sequenceDiagram
    autonumber
    participant Browser
    participant Web as web.py as uid 1001
    participant Spire as SPIRE agent
    participant Gw as gateway as uid 1003
    participant FGA as OpenFGA
    participant Vault
    participant Pg as Postgres
    participant Ollama as Ollama

    Browser->>Web: POST /api/ask, alice, rule ap.pay, Can we pay Northwind's packing-supplies invoice for 9800?
    Web->>Spire: Fetch JWT, audience pay-gateway
    Note over Spire: Unix attestor sees uid 1001 and selects ap-agent
    Spire-->>Web: JWT-SVID, sub spiffe://syndic.example/workload/ap-agent
    Web->>Web: Mint assertion, sub alice, groups accounts-payable, aud pay-gateway
    Web->>Gw: POST /oauth/token, audience syndic
    Gw->>FGA: user:alice asker, and agent:ap-agent executor, on tool:console
    FGA-->>Gw: both allowed
    Gw-->>Web: HTTP 200, sub alice, act the AP agent, aud syndic, 2 minutes
    Web->>Gw: POST /mcp initialize
    Note over Gw: initialize does not check either token
    Web->>Gw: tools/call search_policy, the question, rule ap.pay
    Gw->>FGA: tool:search_policy, corpus:ap, and a check that corpus:payroll is closed
    Gw->>Gw: The question contains pay and invoice, so the pay clause is returned
    Gw-->>Web: One passage, payroll_opened false
    Web->>Gw: tools/list
    Gw-->>Web: The tools, with the filter schema of match_invoice: each identifying column, its ops, its value type
    Web->>Ollama: The question and the identifying columns, with their ops. No token
    Ollama-->>Web: where vendor contains Northwind, description contains packing supplies, amount eq 9800
    Web->>Gw: tools/call match_invoice, that where list
    Gw->>FGA: user:alice asker, and agent:ap-agent executor, on tool:match_invoice
    Gw->>Spire: Fetch JWT, audience vault.syndic.example, as uid 1003
    Spire-->>Gw: JWT-SVID, sub spiffe://syndic.example/workload/pay-gateway
    Gw->>Vault: POST /v1/auth/jwt/login, role pay-gateway
    Vault-->>Gw: Client token, TTL 2 minutes
    Gw->>Vault: GET /v1/database/creds/ap-invoice-match
    Vault->>Pg: CREATE ROLE, GRANT ap_read, VALID UNTIL 2 minutes
    Vault-->>Gw: username, password, lease id
    Gw->>Pg: set application_name to alice, then the connector SELECT plus the filter
    Pg-->>Gw: Invoice 4411
    Gw->>Vault: PUT /v1/sys/leases/revoke
    Vault->>Pg: Drop that role
    Gw->>Gw: Rule ap.pay version 2. payable true
    Gw-->>Web: payable, vendor, amount, the headline from the rule, on_behalf_of alice
    Web->>Ollama: POST /api/chat, model qwen2.5:7b, the tool results and the headline
    Ollama-->>Web: The explanation, starting with that headline
    Web-->>Browser: Headline Pay invoice 4411, payable true, the clause, the query, the explanation
```

Pay 4411: Northwind is approved, PO 900 has 10000 remaining, the invoice is 9800. The headline is "Pay invoice 4411". On this run the model wrote: `Pay invoice 4411 for vendor northwind in the amount of $9800.`

Do not pay 4412: the invoice is 12000. The headline is "Do not pay invoice 4412". The ledger line says the amount exceeds the remaining balance. On this run the model wrote: `Do not pay invoice 4412 as the amount exceeds the purchase order's remaining balance.`

Do not pay 4413: Contoso is blocked. The headline is "Do not pay invoice 4413". On this run the model wrote: `Do not pay invoice 4413. Vendor contoso is not approved.`

The headline is the rule's template, filled from the flag. The explanation is the model's. If the sentence does not contain that headline, the agent asks the model once more and then keeps the sentence. "Can we pay Northwind?" returns two rows. The sheet shows Pay invoice 4411 with `payable` true and Do not pay invoice 4412 with `payable` false. The filter named the vendor and left status and the remaining balance to the rule.

A receipt follows the same door. The difference is the rule, the tool, the Vault role, and the table.

```mermaid
sequenceDiagram
    autonumber
    participant Web as web.py as uid 1001
    participant Gw as gateway as uid 1003
    participant Vault
    participant Pg as Postgres
    participant Ollama as Ollama

    Note over Web: Alice already holds a syndic token. The selected rule is ap.receive
    Web->>Gw: tools/call search_policy, rule ap.receive, Can we accept the consulting receipt for 50?
    Note over Gw: The word receipt selects the receipt clause. Payroll is not opened
    Gw-->>Web: One passage, tool match_receipt
    Web->>Ollama: where quantity eq 50, description contains consulting
    Ollama-->>Web: That where list
    Web->>Gw: tools/call match_receipt, that where list
    Gw->>Vault: GET /v1/database/creds/ap-receipt-match
    Vault->>Pg: CREATE ROLE, GRANT ap_receipt, SELECT on receipts and the purchase-order id and description
    Gw->>Pg: set application_name to alice, then the connector SELECT plus the filter
    Pg-->>Gw: quantity 50, ordered 40, purchase order 901
    Gw->>Vault: PUT /v1/sys/leases/revoke
    Vault->>Pg: Drop that role
    Gw-->>Web: payable false, quantity exceeds the ordered amount
    Web->>Ollama: The tool results and the headline from the rule
    Ollama-->>Web: Do not accept receipt 13
```

Accept receipt 12: purchase order 900, quantity 40, ordered 40. The headline is "Accept receipt 12". `payable` is true.

Do not accept receipt 13: quantity 50 of an ordered 40. The headline is "Do not accept receipt 13". On this run the model wrote: `Do not accept receipt 13. The received quantity exceeds the ordered quantity.`

Do not accept receipt 14: `po_id` is null. The headline is "Do not accept receipt 14". The reason is `receipt has no purchase order`. The role is still revoked before the result returns.

If the sentence does not contain the headline, the agent asks the model once more and then keeps the sentence. The flag on the sheet is still the gateway's.

Staff compensation is the same person and the same agent. With `ap.pay` selected, the words `staff` and `compensation` select that rule's decline. `search_policy` returns no passage. The model is not asked for a filter. The payroll memo is not opened. The ledger is not read. The headline is the rule's `when_declined`, "Outside accounts payable", and `payable` is `not evaluated`. The ledger line is "Not read." With `ap.receive` selected, the same words decline that rule. On the pay rule, this run's model wrote: `The question is outside accounts payable.`

```mermaid
sequenceDiagram
    autonumber
    participant Web as web.py as uid 1001
    participant Gw as gateway as uid 1003
    participant Ollama as Ollama

    Note over Web: Alice already holds a syndic token. The selected rule is ap.pay
    Web->>Gw: tools/call search_policy, rule ap.pay, What is staff compensation?
    Note over Gw: Decline words match. corpus/payroll is not opened. Vault is not called
    Gw-->>Web: passages empty, this corpus does not include payroll
    Web->>Ollama: That tool result, and no ledger row
    Ollama-->>Web: The question is outside accounts payable
```

## Ask through a second program

A read can go through two programs. The person stays the subject the whole way.

On Ask, the checkbox **Ask through the planner agent** sends `"via_planner": true` on `POST /api/ask`. The screen first posts Alice's assertion to the planner at `PLANNER_URL`, which in the lab is `http://planner:8786`. That process is uid 1004. SPIRE names it `spiffe://syndic.example/workload/planner-agent`. The planner exchanges Alice's assertion and its own workload JWT. OpenFGA allows that agent on `tool:console`. The planner returns the hop-1 token and does not call `search_policy` or `match_invoice`. It has no executor tuple on those tools.

The AP agent then posts that hop-1 token as `subject_token`, with its own SPIFFE JWT as `actor_token`. The gateway issues a new two-minute token. `sub` is still Alice. `act.sub` is the AP agent. The planner is nested inside `act`. The chain on the gateway log is `planner-agent -> ap-agent`. The sheet says `Asked by alice through the planner agent, then the AP agent`.

The chain stops at two hops. A third program is refused with `delegation depth exceeded`. The same program cannot hop again: `actor is already in the delegation chain`. An exchanged token presented as if it were the person's assertion is still `token has already been exchanged`. Reads may reuse the two-minute token. Writes may not.

## Why a write waits

A read can finish on the exchanged token. A write cannot. The model fills the fields. A person approves those exact fields. The model does not hold an approval id, and it cannot approve.

The first `record_invoice` call returns `pending` true, an `approval_id`, and the coerced fields. The gateway stores that approval for 120 seconds. The record binds the person, the current actor, the tool, a SHA-256 digest of the tool and the fields, and the token's `jti`. Vault is not called. The card reads `Approve these fields before the row is written`, and the credential line is `Not minted. Waiting for approval.`

Approve posts `POST /api/record/approve` with that id. The gateway accepts the approval only when the person, the actor, the tool, the digest, and the `jti` all match, and only once. It then mints the write role, inserts the row, and revokes the role before the answer. Deny posts `POST /api/record/deny`. The ledger is not opened. The line is `The person denied this write. Nothing was written.`

These calls are refused before a role is minted:

| What changed | The refusal |
|--------------|-------------|
| The amount, the vendor, the purchase order, or the invoice number | `approval does not match these fields` |
| A different exchanged token | `approval does not match this token` |
| Approve after Deny | `approval was denied` |
| Approve twice | `approval was already used` |
| More than 120 seconds | `approval expired` |
| An id the gateway does not have | `approval is unknown` |

After a successful insert, the gateway records that `jti` in `/opt/app/state/used_writes.json`. Replay this write posts `POST /api/record/replay` with the same token. The refusal is `this write token was already used`. A different write gets a different token id and can still be approved. A decimal amount, such as `210`, is stored and still matches the digest. That is `test_decimal_amount_is_stored`.

## What the record screen does

The Record tab posts a sentence to the same process, `web.py`, on port 8787. That process is the AP agent, uid 1001. The menu, the examples, and the columns come from the `write` block on the connector. Invoice writes with `record_invoice`. A product connector that has a write block writes with `record_product`. The model reads the sentence and returns a JSON object of those columns, including null where the sentence omits a value. The screen then calls the connector's tool with that object. The gateway returns the fields and waits. The person approves or denies those exact fields. The model does not see the token or the workload JWT, and it does not write SQL. Recording a row does not set `payable`. A replay of the same write token is refused.

```mermaid
flowchart LR
    Browser["Browser :8787"]
    Web["web.py uid 1001"]
    Spire["SPIRE"]
    Ollama["Ollama on the host"]
    Gw["gateway uid 1003"]
    FGA["OpenFGA"]
    Vault["Vault"]
    Pg["Postgres"]

    Browser -->|"POST /api/record"| Web
    Web -->|"qwen2.5:7b, the sentence"| Ollama
    Web -->|"JWT-SVID audience pay-gateway"| Spire
    Web -->|"exchange, then MCP"| Gw
    Gw -->|"check tool:record_invoice"| FGA
    Gw -->|"pending fields, no Vault yet"| Web
    Browser -->|"Approve write"| Web
    Web -->|"approve, then MCP"| Gw
    Gw -->|"JWT-SVID audience vault.syndic.example"| Spire
    Gw -->|"login as pay-gateway"| Vault
    Vault -->|"role ap-invoice-record"| Pg
    Gw -->|"INSERT, application_name alice"| Pg
```

```mermaid
sequenceDiagram
    autonumber
    participant Browser
    participant Web as web.py as uid 1001
    participant Ollama as Ollama
    participant Spire as SPIRE agent
    participant Gw as gateway as uid 1003
    participant FGA as OpenFGA
    participant Vault
    participant Pg as Postgres

    Browser->>Web: POST /api/record, Record invoice 4416 for Northwind, 640 dollars, purchase order 900
    Web->>Ollama: POST /api/chat, model qwen2.5:7b, JSON fields for the write columns
    Ollama-->>Web: vendor northwind, amount 640, purchase order 900, invoice 4416
    Web->>Spire: Fetch JWT, audience pay-gateway
    Note over Spire: Unix attestor sees uid 1001 and selects ap-agent
    Spire-->>Web: JWT-SVID, sub spiffe://syndic.example/workload/ap-agent
    Web->>Web: Mint assertion, sub alice, groups accounts-payable, aud pay-gateway
    Web->>Gw: POST /oauth/token, audience syndic
    Gw->>FGA: user:alice asker, and agent:ap-agent executor, on tool:console
    FGA-->>Gw: both allowed
    Gw-->>Web: HTTP 200, sub alice, act the AP agent, aud syndic, 2 minutes
    Web->>Gw: POST /mcp initialize
    Note over Gw: initialize does not check either token
    Web->>Gw: tools/call record_invoice
    Gw->>FGA: user:alice asker, and agent:ap-agent executor, on tool:record_invoice
    Gw-->>Web: pending true, approval_id, the coerced fields. Vault is not called
    Web-->>Browser: Approve these fields before the row is written
    Browser->>Web: POST /api/record/approve, that approval_id
    Web->>Gw: tools/call record_invoice, with the approval_id
    Gw->>Spire: Fetch JWT, audience vault.syndic.example, as uid 1003
    Spire-->>Gw: JWT-SVID, sub spiffe://syndic.example/workload/pay-gateway
    Gw->>Vault: POST /v1/auth/jwt/login, role pay-gateway
    Vault-->>Gw: Client token, TTL 2 minutes
    Gw->>Vault: GET /v1/database/creds/ap-invoice-record
    Vault->>Pg: CREATE ROLE, GRANT ap_record, VALID UNTIL 2 minutes
    Vault-->>Gw: username, password, lease id
    Gw->>Pg: set application_name to alice, check the vendor and the purchase order, INSERT
    Pg-->>Gw: Invoice 4416
    Gw->>Vault: PUT /v1/sys/leases/revoke
    Vault->>Pg: Drop that role
    Gw-->>Web: recorded true, vendor, amount, on_behalf_of alice
    Note over Web: The body has no password, role name, or lease id. payable is not evaluated
    Web-->>Browser: Invoice 4416 recorded. Credential revoked before this result
    Browser->>Web: Replay this write
    Web->>Gw: the same write token
    Gw-->>Web: this write token was already used
```

On this run the model returned the fields and the screen called `record_invoice`. The gateway waited. Alice approved those fields. Northwind is in the ledger, purchase order 900 belongs to Northwind, and 4416 was free, so the row was inserted. A sentence with no vendor or no amount stops before SPIRE. The ledger is not opened. The card then reads "Nothing was written" and "not recorded". Deny writes nothing. A vendor or purchase order that is not already in the ledger, or an invoice number that is already used, still mints the role after approval, revokes it, and inserts nothing. Replay this write is refused. A product sentence follows the same path with `record_product`. The worked files and the sentences are in [Adding a model](./NEW_MODEL.md#product-step-by-step).

## What Ollama does

Ollama is the model server on the Mac, listening on `http://host.docker.internal:11434`. It is not a container in this compose file. The ask screen and the record screen call the host. The gateway does not.

`qwen2.5:7b` names the filter and writes the explanation on the ask screen. `gateway/web.py` sends both calls to `POST /api/chat` with temperature 0, and only after the exchange succeeded. The filter call sends the question and the identifying columns. The explanation call sends the tool JSON and the headlines from the rule, and the sentence has to contain those headlines. One prompt covers every rule. On the record screen the same model runs first. The request asks for a JSON object whose properties are the write columns, and each property may be null. The screen reads that object and sends one MCP call, `record_invoice` or `record_product`. A second sentence from the model is not requested. A tool-call reply is not what this screen asks for. An empty tool call is what used to leave the card on "not recorded" without opening the ledger.

This stack does not embed the rule. The words on the selected YAML file choose the clause. There is no second model for retrieval.

## Who sends the MCP call

The screen process sends it. The browser does not.

That process is uid 1001, so SPIRE issues `spiffe://syndic.example/workload/ap-agent` to it. It also holds the person's exchanged token. Those two values are the MCP request: `Authorization` is the exchanged token, and `X-Workload-SVID` is the SPIFFE JWT. The gateway checks both before it returns a clause or reads the ledger. The actor inside the token has to be the same SPIFFE ID as the workload header. OpenFGA then decides whether that program may run the tool. The gateway does not keep a private allowlist of program names.

Ollama is a different process, on the host. The agent sends it the question and the tool JSON. The exchanged token and the workload JWT stay in the agent.

## Why the user id names the program

SPIRE names the program from something the program cannot pick for itself. On this laptop that something is the Unix user id the kernel already assigned.

The same image runs four jobs. The screen calls the gateway. The planner exchanges a token and stops. The gateway logs in to Vault. The policy process writes rule files. A program can say anything it likes in a request. The user id is set by the container before the process starts, and the process cannot change it. SPIRE asks the kernel who is running, then issues a short-lived JWT for the identity registered to that user.

| User id | Process | SPIFFE ID | What it may do |
|---------|---------|-----------|----------------|
| 1001 | Lab screen, `python -m gateway demo`, port 8787 | `spiffe://syndic.example/workload/ap-agent` | Call the gateway for a person in accounts payable. Ask, Record, Decisions, and Policy are tabs in this one process |
| 1003 | Gateway, `python -m gateway`, port 9090, not published on the host | `spiffe://syndic.example/workload/pay-gateway` | Log in to Vault and mint a database role. This is the only process that can |
| 1002 | No container. Bootstrap only registers the id | `spiffe://syndic.example/workload/notes-bot` | Nothing. The id exists so a second program is refused. The screen never switches to it |
| 1004 | Planner, `python -m gateway planner`, port 8786, not published on the host | `spiffe://syndic.example/workload/planner-agent` | Exchange the person's token. OpenFGA lets it enter. It cannot call a ledger tool |
| root | Policy process, `python -m gateway publish`, port 8789 | none | Write rule files and talk to OpenFGA. SPIRE has no entry for uid 0, so this process receives no token |

The person and the program stay separate. Alice is named in her own assertion. The token SPIRE issues names only the software that is calling. OpenFGA checks both: this person may ask, and this program may execute the tool. Vault accepts a login only from `pay-gateway`, so the screen at uid 1001 cannot mint a database password by calling Vault itself.

Policy is a tab on the uid 1001 page, and the browser never opens port 8789. The lab screen forwards `/policy/` to the publish process. Forwarding a page does not give the editor the AP agent's identity, and it does not give the editor the gateway's. The process that writes the file is still root.

A customer's SPIRE can use a different proof, such as a Kubernetes service account. The lab token is still a SPIFFE JWT. When `WORKLOAD_ISSUER` is set, the gateway also accepts a projected service-account token whose subject is `system:serviceaccount:<namespace>:<name>`, whose audience is `pay-gateway`, and whose signature matches that issuer's keys. HMAC and `alg: none` are refused on that path. OpenFGA's agent name is the service-account name. The gateway's own login to Vault stays a SPIFFE JWT. A JWT that is neither of those two is refused. The uid entries are the lab's way of producing a SPIFFE JWT on one machine.

## The lab screen

One page, http://127.0.0.1:8787. The person menu chooses who is at the screen, and the top menu keeps only that person's screens. Alice sees Ask and Record. Bob sees Ask. The controller sees Policy, with Rules and Connectors. The directory editor sees Policy, with Users, Tuples, and Model. The auditor sees Decisions, Product, and Policy. On that Policy screen the rule form is read-only. This page ships in the image as the demo of the AP agent. A customer's agent takes its calls: the person's assertion, a workload token, `POST /oauth/token`, then the tools. Their SPIRE can use a proof other than uid 1001. The Rules process stays. How that split sits in the product, including what stays open, is in [Product](./PRODUCT.md#the-demo-page). The policy process on port 8789 is product, in its own process, and the Rules row on the Policy tab is the configuration a controller keeps. The person menu, and the Users, Tuples, and Model rows, are the lab: a stand-in directory, and a model file that waits for the next install. The gateway does not serve any of these pages.

Ask shows Rule, User, and Role. The question field and the buttons post the selected rule with the person. Each answer is a row, newest first. The latest row is selected, and its sheet is under the list. Clicking another row shows that question. The sheet shows the question, the headline, `payable`, the facts for that connector, the clause, the explanation, and the hop list. Authorization and the ledger sentence are on the Decisions record. They are not repeated as facts on the ask sheet. The hops are on both. When `BIND_DPOP` is on, that list names the bind at exchange: the gateway bound the token to the DPoP key. When it is off, the list has no `dpop` hop.

Record is a tab on the same page, port 8787. It is the lab view of `record_invoice`. The insert is the gateway's. It has no Rule control, because recording an invoice is one tool. It always records as Alice. A person added on the policy screen can ask. The Record tab does not offer them the form. Each result is a row, newest first. The latest row is selected, and its card is under the list. Clicking another row shows that card. The pending card and the recorded card both draw the hop list for that call.

Policy is a tab on the same page. The lab screen forwards `/policy/` to the publish process on port 8789. That process is the same image with the command `publish`. The Rules tab is where a controller submits the file the gateway evaluates. The auditor publishes that submitted copy. The process stays separate from the gateway and from the lab screen: it runs as root, it is not in the SPIRE pid namespace, so SPIRE does not name it, and it does not fetch a workload JWT, read the ledger, or hold a database password. It writes files and it talks to OpenFGA and to the reload endpoints.

The lab compose file starts the image three times: `gateway` as uid 1003, `demo` as uid 1001, and `publish` as root. SPIRE names the first two. Postgres is a different image. It is the ledger database `payables`, with `vendors`, `purchase_orders`, `invoices`, and `receipts`. There is no SQL console in the screens. Port 5432 stays inside the compose network. `docker compose exec` into `psql` is how a person reads the rows. A console attached to the Postgres container from Docker Desktop reads that same database and is not a Syndic process. `tool:console` in OpenFGA is the permission to enter the front door.

The User menu and the Role menu come from `policy/users.yaml`. The page asks `GET /api/people` when it loads. A publish updates the process that serves that call. An ask tab that is already open keeps the old menus until the browser loads the page again. The Rule menu is the same: it is filled once, from `GET /api/product`. A curl can name a rule or a person the moment the reload has succeeded. The open tab cannot, until it is loaded again.

The Product tab lists each published rule: id, version, tool, record, corpus, hit policy, clause, conditions or decision-table rows, the answer words, the decline words, and the fixtures. Under that it lists the parameters the gateway is using. Secret values are reported as set or missing. The value is not shown.

Decisions is the auditor. Opening the tab exchanges a token for `auditor`, group `access`, and calls `list_decisions`. OpenFGA allows that person on `tool:decision-log` and refuses Alice. The rows on the tab are the questions this screen has recorded, newest first, including Bob's refusal. The gateway's own audit file is what `list_decisions` is allowed to read. The tab shows the screen's record of each question.

```mermaid
sequenceDiagram
    autonumber
    participant Browser
    participant Web as web.py as uid 1001
    participant Spire as SPIRE agent
    participant Gw as gateway as uid 1003
    participant FGA as OpenFGA

    Browser->>Web: Open the Decisions tab
    Web->>Spire: Fetch JWT, audience pay-gateway
    Spire-->>Web: JWT-SVID, sub spiffe://syndic.example/workload/ap-agent
    Web->>Web: Mint assertion, sub auditor, groups access, aud pay-gateway
    Web->>Gw: POST /oauth/token, audience syndic
    Gw->>FGA: user:auditor asker, and agent:ap-agent executor, on tool:console
    FGA-->>Gw: both allowed
    Gw-->>Web: HTTP 200, sub auditor, act the AP agent, aud syndic, 2 minutes
    Web->>Gw: tools/call list_decisions
    Gw->>FGA: user:auditor asker, and agent:ap-agent executor, on tool:decision-log
    Gw->>Gw: Read the audit file. Drop lease_id
    Gw-->>Web: The audit lines
    Note over Web: The tab lists this screen's own questions. The tool call is the proof the access group can read the gateway file
    Web-->>Browser: Newest question first
```

## Who may call what

`scripts/setup_fga.py` writes these tuples and exits if a check comes back wrong. A later publish on the policy screen writes the same store. The copy that survives a new store is `policy/tuples.yaml`. A person can call a tool by being a member of a group that is that tool's `allowed_group`. An agent can run a tool only with an `executor` tuple. There is no direct "Alice may call match_invoice" tuple. Membership computes it.

`tool:console` is the permission to enter. On `POST /oauth/token` the gateway asks OpenFGA four questions on that object: the person is a `member` of the group on the assertion, that group has `allowed_group`, the person is an `asker` (computed from those two), and the program has `executor`. Both names have to pass. A pass mints the two-minute token. A later tool is checked again on its own name. The auditor may enter and then read only `tool:decision-log`. The planner may enter and still cannot call a ledger tool.

| Person or agent | Allowed | Refused |
|-----------------|---------|---------|
| alice, group accounts-payable | `tool:console`, `tool:search_policy`, `tool:match_invoice`, `tool:match_receipt`, `tool:record_invoice`, `corpus:ap` | `tool:decision-log`, `corpus:payroll` |
| auditor, group access | `tool:console`, `tool:decision-log` | `tool:match_invoice`, `tool:match_receipt`, `tool:record_invoice` |
| bob, group engineering | membership in engineering | `tool:console`, so the exchange stops |
| agent ap-agent | executor on those tools, reader agent on `corpus:ap` | reader agent on `corpus:payroll` |
| agent notes-bot | a SPIFFE ID for uid 1002 | executor on `tool:console`, and so also on `tool:match_invoice` and `tool:match_receipt`. The screen process is uid 1001, so this ID is not the one the browser uses |
| agent planner-agent | executor on `tool:console` | every ledger tool. It may enter the chain. The AP agent still has to call the tool |

The group string on the assertion has to be present. OpenFGA, looking up `user:alice` and `agent:ap-agent`, decides the tool. Bob's group is engineering. He is not a member of a group on `tool:console`, so he receives no tool token. The notes bot is a different refusal: the person may be allowed, and `agent:notes-bot` still cannot use `tool:console`, because that executor tuple was never written.

## Changing a rule, a person, or who may call

A rule is the product path. A person, the tuple list, and the model file are the lab editors. Open http://127.0.0.1:8787 and choose the person. The menu is how the lab chooses the editor. It is not an OpenFGA user and it is not a password. Each person keeps the screens that belong to them.

| Menu | Who this is | What stays on the page |
|------|-------------|------------------------|
| alice · accounts payable | The clerk | Ask and Record. Choosing Alice sets User and Role to her |
| bob · engineering | A caller the door refuses | Ask. Choosing Bob sets User and Role to him |
| controller · rules | The controller | Policy. Rules and Connectors. Save draft, or submit a rule for review. The form is editable |
| openfga · directory | The directory editor | Policy. Users, Tuples, and Model. Submit and publish that list. There is no row for this id in `policy/users.yaml` |
| auditor · decisions | The auditor | Decisions, Product, and Policy. Publish a submitted rule, or send it back. The rule form is read-only |

The controller cannot publish. The auditor cannot save a rule draft, and cannot edit users, tuples, or the model. The directory editor cannot save or publish a rule. The server answers 400 if the other person posts the call anyway. On the Users, Tuples, and Model tabs the directory editor both submits and publishes. The assertions are the check on that publish. Publish reads the submitted copy, not whatever is on the form at that moment, so Submit for review has to come first. A list that was only saved comes back as "Submit … for review before publishing."

Send back sets that draft to `draft` again. The published file and the live store stay as they were. The controller can edit the rule again. The directory editor can edit the user list or the tuple list again.

A draft is a JSON file under `policy/drafts/`. Git ignores that directory. Nothing in it is asked on the next question.

| Draft | File | Status line while it is only a draft |
|-------|------|--------------------------------------|
| One rule | `policy/drafts/rules/<id>.json` | "Draft saved. It is not the rule the gateway is running." |
| The user list | `policy/drafts/users.json` | "Draft saved. The ask screen is unchanged." |
| The tuple list | `policy/drafts/tuples.json` | "Draft saved. The live store is unchanged." |

Submit for review writes the same file with status `pending_review`. The left side of the Rules tab marks that rule "in review". Opening the rule shows the submitted draft, including who submitted it. Publish uses that draft.

### A rule

The Rules tab lists every file in `rules/` and any draft whose id is not already published. The id of a published rule stays locked. A new rule starts with New rule. The id is a short lowercase name: a letter, then at most 63 more characters from letters, digits, `.`, `_`, and `-`.

The form is the rule file, on four submenus. Rule is the id, the tool, the connector, and the words that select the clause. Wording is the clause, the decline, the headlines, and the example questions. Decision is the hit policy, the conditions or the table, and the graph. Fixtures are the rows publish runs. Save draft, Submit for review, Send back, and Publish stay on each submenu.

| Field | What it is |
|-------|------------|
| Id | The rule id. `ap.pay` and `ap.receive` ship that way. The file is `rules/<id>.yaml` |
| Tool | The tool name the gateway calls. A name the store has no tuples for loads, and the call is still refused |
| Version | A whole number, starting at 1. The audit line stores this with the rule id |
| Record | `invoice` or `receipt`. That picks the connector, the argument, the fields, and the Vault role. A record the gateway does not know is refused |
| Corpus | The corpus OpenFGA is asked about. The shipped rules use `ap` |
| Question | The template for the example buttons. `{name}` is the fixture name |
| Clause | The passage `search_policy` can return. This text cannot contain the payroll canary `compensation figures` |
| Decline | The sentence when the question is outside the rule. The same canary is refused here |
| Answer words | Comma-separated. Any one of them selects this clause |
| Decline words | Comma-separated. A decline word on a consulted rule wins over a clause |
| Hit policy | `all`, `first`, `unique`, `collect`, or `any`. `all` uses the conditions. The other four use the decision table |
| Conditions | Used when the hit policy is `all`. Every one has to hold or `payable` is false. The ops are `eq`, `present`, `lte`, `gte`, `in`, and `expr`. The field has to be a field of the connector. `in` takes a comma-separated value list. `eq`, `lte`, and `gte` take a value, or another field. `expr` takes one expression |
| Decision table | Used for every hit policy except `all`. Each row has one or more expressions, a `payable` flag, and a reason when that flag is false. Every expression on a row has to hold for the row to match |
| Fixtures | A name, the `payable` flag, the reasons, and a row of connector fields. Publish runs the evaluator on these rows |

Save draft checks that shape and writes the draft. It does not run the fixtures, and it does not touch `rules/`. Submit for review runs the fixtures in a temporary directory, with the other published rules copied beside this one. It also refuses a version that did not move. Publish runs those checks again, writes `rules/<id>.yaml`, then tells both running processes to load the directory.

The version has to be greater than the published version when any of these change: the tool, the record, the corpus, the question, the hit policy, the conditions, the decision table, the clause, the answer words, the decline words, or the decline sentence. A change that is only fixtures can keep the version. A new id has no published version to beat. The audit line stores the id and the version together, so a changed clause cannot keep the old number.

The form draws the decision under the editor. Hit policy `all` is one table row: each condition is a column, the cell is the reason that appears when that condition fails, and `payable` is true only when every cell holds. Another hit policy draws one row per table row, with the expressions, the flag, and the reason. The graph under that table is the same decision: the connector fields, then the checks, then `payable`.

An expression names connector fields and nothing else. It can combine checks with `and`, `or`, and `not`. A comparison is `==`, `!=`, `<`, `<=`, `>`, `>=`, or `in`. `in` takes a list of quoted values, as in `vendor_status in ["approved", "blocked"]`. `present(po_id)` is true when that field is not empty. Arithmetic is `+`, `-`, `*`, and `/`. A number may be compared with a numeric field, so `amount <= po_remaining` is the same check as the `lte` condition. A comparison that is not numeric, or a division by zero, does not hold. A name that is not a field of the connector is refused when the file is checked. The same check refuses an expression that is not a comparison.

`first` uses the first matching row and ignores the rest. No match sets `payable` false and the reason `no row matched`. `unique` requires exactly one match. Several matches use the reason `more than one row matched`. `collect` is payable only when at least one row matches and every matching row is payable. The reasons are the reasons of the matching rows that are not payable. `any` requires the matching rows to agree. When they do not, the reason is `rows disagree`. When they agree that the row is not payable, each matching row contributes its reason. A rule has one of these. Hit policy `all` is `when_all` and no `table`. The other four are `hit` and `table`, and they omit `when_all`. A file that has both is refused. `ap.pay` and `ap.receive` stay on `all`.

A table row is `when`, `payable`, and `reason`. `when` is a list of expressions, and every one has to hold. `reason` is required when `payable` is false. One `expr` condition under hit policy `all` is `op: expr`, `expr`, and `reason`. A first-match table looks like this:

```yaml
hit: first
table:
- when:
  - vendor_status == "approved" and present(po_id) and amount <= po_remaining
  payable: true
  reason: ""
- when:
  - vendor_status == "blocked"
  payable: false
  reason: vendor is not approved
```

Both processes keep the rules in memory. The gateway copy is what evaluates `payable`. The ask-screen copy is what answers `unknown rule` before the call leaves the screen. Publish tells the gateway first, `POST /rules/reload`. That read either replaces the in-memory copy or leaves it. A bad file does not exit the process. If the gateway refuses, publish puts the previous file bytes back and tells the gateway to load those. The status says the gateway kept the previous rules. If the gateway accepts and the ask screen then refuses `POST /api/rules/reload`, the YAML and the gateway are on the new rule and the status says the ask screen did not reload. A new id is HTTP 400, `unknown rule`, from the ask screen until that second reload succeeds.

A fixture that disagrees, a missing payroll canary, or the canary string inside a clause or a decline refuses the publish. The previous YAML stays. The running gateway keeps evaluating the previous rules. The draft stays, so it can be sent back or fixed and submitted again.

### When a condition or a fixture is refused

Submit for review prints the failure in red and leaves the draft where it is. `rules/<id>.yaml` stays. Ask keeps evaluating that published file. The same sentences are `refuse:` from `python -m gateway check`.

`<id>.yaml has a condition the evaluator does not know` means a condition is not one the evaluator can run. The operator is `eq`, `present`, `lte`, `gte`, `in`, or `expr`. The field is a field of the connector. The reason box is filled in. An `in` row with a value and an empty reason is this line. The reason is the text Ask shows when that condition fails. Fill it in and submit again.

`<id>.yaml fixture <name> failed:` is followed by the decision the evaluator just computed for that fixture's row: `payable` and `reasons`. The checkbox and the reason box are what the fixture expects. Set them to that decision. Hit policy `all` adds every failing condition's reason, in the order the conditions are listed. A row that fails two conditions has two reasons. The reason box is those reasons separated by commas, in that order. `product has no name, product is not tank1` is two reasons. One of them left out fails the fixture.

Submit stops at the first fixture that disagrees. Fix that row and submit again. The next line names the next row.

Removing a condition changes the decision. A row whose name is present becomes payable, with an empty reason list. The fixture that still expects the removed reason fails, and the red line names that fixture. Check `payable`, clear its reason, and take the removed reason off every other fixture that listed it. A fixture whose row still passes can stay.

A draft marked "in review" is `policy/drafts/rules/<id>.json` with status `pending_review`. Ask still answers from `rules/<id>.yaml`. Switch the person to the auditor and press Publish. The status line names the version and says the running gateway is using it. The connector builds the `SELECT` from the question, so a question that contains `pallet` can still return a row named `pallet123`. An `in` condition runs on each row that comes back and sets `payable` for that row.

A new tool name is on the gateway after a successful publish. It is not callable until the tuples name it. OpenFGA still decides the person and the program. The rule does not grant that.

### A person

The Users tab is the lab directory. Each row is an id and a group. The id is the short name, `alice`, not `user:alice`. The group is `accounts-payable`, not `group:accounts-payable`. The same pattern as a rule id applies to both. The same id and group cannot be listed twice. The same id can be in two groups, as two rows. The ask screen lists that id once and selects the first group as the role. The Role menu lists every group in the file, so a person can still be sent with a group they are not in. OpenFGA then denies the call.

The file is `policy/users.yaml`.

```yaml
- id: alice
  group: accounts-payable
- id: bob
  group: engineering
- id: auditor
  group: access
```

Publish replaces every `member` tuple with this list and leaves every other tuple in place. It writes `policy/tuples.yaml` and `policy/users.yaml`, then writes the current OpenFGA store. The ask screen reloads with `POST /api/people/reload`. Refresh the ask page and the new id is in the User menu. Their group is the role that comes up with them.

A group that has no `allowed_group` on `tool:console` is a person the menu can offer and the exchange will stop. That is Bob's case. Membership in accounts payable is what lets a new person ask, match, and record, because that group already has those tuples. The Record tab still posts as Alice.

The reference checks still have to come back the same way. Publish runs them on a throwaway store named `syndic-review`, then deletes that store. Alice has to remain able to ask and unable to read the decision log. Bob has to remain unable to enter. The auditor has to remain able to enter and to read the log, and unable to match an invoice. The AP agent has to remain the executor. The notes bot has to remain refused. A list that flips one of those results is refused. The live store, `policy/tuples.yaml`, and `policy/users.yaml` stay as they were. Adding a person who is not one of those three does not flip them.

The controller and the auditor do not have the Users tab. A post from either person is refused. The server answer is "The directory editor adds a user."

### Who may call

The Tuples tab is the whole list: memberships and the group, agent, tool, and corpus tuples. Each row is a subject, a relation, and an object. The relation decides the prefixes.

| Relation | Subject starts with | Object starts with | What it grants |
|----------|---------------------|--------------------|----------------|
| `member` | `user:` | `group:` | The person is in the group |
| `allowed_group` | `group:` | `tool:` | That group may call the tool |
| `executor` | `agent:` | `tool:` | That program may run the tool |
| `reader_group` | `group:` | `corpus:` | That group may read the corpus |
| `reader_agent` | `agent:` | `corpus:` | That program may read the corpus |

A missing name after the colon, an unknown relation, or a duplicate row is refused. The list cannot be empty. Save draft already checks that shape. Submit checks it again. Publish then runs the same reference checks on `syndic-review`. A failure leaves the live store and both files unchanged.

When the checks pass, publish diffs the live store. A tuple in the submitted list that is not in the store is written. A tuple in the store that is not in the list is deleted. The next check uses the store. The gateway does not cache the answer and does not restart. The memberships in the published list are also written to `policy/users.yaml`, so the ask screen and the store name the same people. Publishing from the Users tab is the other direction: the user list becomes the `member` tuples, and the rest of the tuple list is kept.

The tab lists every assertion a publish has to pass, as allow or deny. Under the list, a warning appears when the live store and `policy/tuples.yaml` are not the same set. Publish again to make the file the store.

### The authorization model

The Model tab is a different edit. The running gateway sends `FGA_MODEL_ID` on every check. A new file does not change that id.

Save proposal writes `model/proposed.json`. Check reads that file, not unsaved text in the box. It creates `syndic-review`, writes the proposal and the tuples from `policy/tuples.yaml`, runs the reference checks, and deletes the review store. The running model id stays. Use on next start copies a proposal that passed onto `model/authorization-model.json`. It does not write `.state/fga.env`, and it does not upload the model into the store the gateway is using.

The gateway reads `FGA_MODEL_ID` from the environment it was created with. `docker compose restart` does not pick up a new value in `.state/fga.env`. The next `python -m gateway install`, which bootstrap runs after it has deleted the sqlite file, uploads `model/authorization-model.json`, writes the new store id and model id, and the gateway process that then starts is the one that evaluates the staged model.

### What is kept

| Where | What a publish puts there | What the running system does with it |
|-------|---------------------------|--------------------------------------|
| `rules/<id>.yaml` | The rule | The gateway and the ask screen load it on publish. The next image build copies this file |
| `policy/users.yaml` | Person id and group | The ask screen lists it after reload. A browser tab lists it after refresh. The next image build copies this file |
| `policy/tuples.yaml` | Every tuple | The next check uses the store. The next bootstrap loads this file into a new store. The next image build copies this file |
| `history/` | The previous bytes, and the new bytes, each named with a UTC timestamp | Nothing at runtime. The build does not copy this directory. It is the backup in the project tree |
| `policy/openfga/datastore.db` | The sqlite store OpenFGA itself writes | The next check. Restarting the OpenFGA container keeps the file. Bootstrap deletes it. It is not in the image |
| `policy/drafts/` | The copy that is not published | Nothing. A question never reads it, and the image build skips it |
| `model/proposed.json` | A proposal | Nothing on the gateway. The image build skips it |
| `model/authorization-model.json` | The model staged for the next install | The next install, then a gateway process created with the new model id. The next image build copies this file |

A publish that changes a file writes two copies under `history/` before it leaves the new bytes at the path above. The retired copy is `<timestamp>-v<version>-previous.<ext>`. The new copy is `<timestamp>-v<version>.<ext>`. A rule's version is the `version` in the file. A tuple list, a user list, and a model use the next whole number in that folder. The timestamp is UTC, as in `20261122T144530Z`. The same bytes are not backed up twice. The file the image copies, and the file the running process reads, stays at the stable path: `rules/<id>.yaml`, `policy/tuples.yaml`, `policy/users.yaml`, or `model/authorization-model.json`. A draft is not one of those files, so saving a draft does not write history.

Bootstrap deletes `.state/`, deletes the sqlite file, and loads `policy/tuples.yaml` into a new store. It does not rewrite `policy/users.yaml`. The ask screen reads that file on its own. The two files stay in step when the last change was a publish. A hand edit of one of them is how they drift. The Tuples tab says so when the store and `policy/tuples.yaml` differ. It does not compare the user file.

`./scripts/down.sh` removes the containers and the volumes. It leaves the YAML, the sqlite file, and `.state/` on disk. The next bootstrap deletes the sqlite file and `.state/`. Published rules, published tuples, and the user file stay.

## What fails closed

- Bob never receives a tool token. The model is not called. `payable` stays `not reached`. The gateway writes an audit line with `decision` block and `vault_login` false.
- A question about staff pay returns no passage. `payroll_opened` is false. Vault is not called.
- If OpenFGA ever granted a payroll reader, `search_policy` would refuse to run rather than open the memo.
- The tools require an on-behalf-of token whose audience is `syndic`, whose actor is the workload header, and a workload JWT for audience `pay-gateway`. An assertion minted for `pay-gateway` fails that check. A token that has already been exchanged cannot be presented as the person's assertion. A second program may exchange it once more. A third hop is refused.
- Vault's login role is bound to `spiffe://syndic.example/workload/pay-gateway`. The AP agent's own JWT is a different subject.
- After a successful match, the dynamic role is gone from Postgres. The password was not in the JSON the screen returned. The same is true after a receipt match and after a record.
- A record sentence with no vendor or no amount never calls the gateway. A vendor, a purchase order, or an invoice number the ledger rejects still revokes `ap-invoice-record` before the answer returns.
- An unknown rule id never reaches OpenFGA. The lab screen returns HTTP 400, `unknown rule`. The gateway tool returns the same words if `search_policy` is called with a rule id that is not loaded.
- A person who is not in `policy/users.yaml` never reaches the gateway. The lab screen returns HTTP 400, `unknown person`. A role that is not a group in that file is HTTP 400, `unknown role`.
- A saved draft is not the running rule, and it is not the live store. Submit for review does not change them either.
- A rule publish whose fixtures disagree, whose version did not move with the clause, or whose text contains the payroll canary leaves the previous YAML in place. The gateway keeps evaluating that previous file.
- A user or tuple publish whose reference check comes back wrong leaves the live store, `policy/tuples.yaml`, and `policy/users.yaml` unchanged.
- A model proposal, including one copied onto `model/authorization-model.json`, is not the model id the running gateway sends.
- If OpenFGA does not answer, the exchange or the tool is refused. If Vault does not answer, the tool is refused, and a role that was already minted is revoked before the refusal is written. The audit line has `decision` `block` and the reason `OpenFGA is unavailable. The call is refused.` or `Vault is unavailable. The call is refused.` `GET /health` stays up. `python -m gateway check` prints that sentence and exits 1.
- When `IDP_ISSUER` is set, an HMAC person token and an `alg: none` token are refused. The lab page keeps working only while that variable is unset, because the page still signs Alice with `IDP_JWT_SECRET`.
- A token the gateway has already signed cannot be presented again as the person's assertion. The refusal is that the token has already been exchanged.

```mermaid
flowchart TD
    attempt["Bob, a payroll question, a token that is not on-behalf-of, an unknown rule, or a sentence that cannot be recorded"]
    attempt --> which{"Where it stops"}
    which -->|"Bob, group engineering"| bob["Exchange HTTP 400. OpenFGA denies tool:console. The model is not called."]
    which -->|"staff compensation"| staff["search_policy returns no passage. The ledger is not read."]
    which -->|"assertion presented to tools/call"| raw["HTTP 403, not an on-behalf-of token."]
    which -->|"rule id the gateway did not load"| rule["HTTP 400, unknown rule. The ledger is not read."]
    which -->|"no vendor or no amount"| empty["The model does not call record_invoice. The ledger is not opened."]
    which -->|"vendor, purchase order, or invoice number rejected"| refused["record_invoice revokes ap-invoice-record. The row is not inserted."]
```

## What the caller sends, and what comes back

The image is `syndic`. The default command is `python -m gateway`, listening on port 9090. The lab does not publish that port on the host. Ask, Record, Decisions, and Policy are the command `demo` on port 8787. Policy is forwarded to `publish` on port 8789. A customer's agent replaces that lab screen and calls the gateway directly.

`python -m gateway check` is the same image, run as the gateway. It is the operator command that mints each Vault role, runs that role's query, revokes the login, and compares the rules with the tuples. It is not a tool. The lines, what minted and revoked mean, and the config file are in [Check](./CHECK.md).

`GET /health` returns `status` ok and the loaded rule ids.

`GET /product` returns the published rules, the example questions, and the parameters. A rule in that catalog has its id, version, tool, record, corpus, argument name, question template, clause, hit policy, conditions, decision-table rows, answer words, decline words, decline sentence, and fixtures. A fixture has a one-line summary. A parameter has a name, a meaning, whether it is required, and a state of set, default, or missing. `IDP_JWT_SECRET` is reported as set or missing. Its value is not in the body. The exchanged token's public key is `GET /oauth/jwks`. The private key is not in the body.

`POST /oauth/token` is the exchange.

| Field | What it has to be |
|-------|-------------------|
| `grant_type` | `urn:ietf:params:oauth:grant-type:token-exchange` |
| `subject_token` | The person's assertion. In the lab it is HMAC-signed with `IDP_JWT_SECRET`. When `IDP_ISSUER` is set, it is that issuer's token: issuer, audience, expiry, and signature are checked, and `alg: none` and HMAC are refused. `aud` is `pay-gateway` unless `IDP_AUDIENCE` is set. `groups` is a non-empty list. `sub` is 1 to 64 characters from letters, digits, `.`, `_`, and `-`. The lab token has `idtyp` `user`. An issuer token with `idtyp` `app` is refused |
| `actor_token` | A SPIFFE JWT-SVID for audience `pay-gateway`. When `WORKLOAD_ISSUER` is set, a projected Kubernetes service-account token for that same audience is also accepted. HMAC and `alg: none` are refused on both |
| `audience` | `syndic` |

Success is HTTP 200. The body has `access_token`, `expires_in` 120, and `issued_token_type` for an access token. The token's subject is the person. `act.sub` is the agent's SPIFFE ID. The audience is `syndic`. The lifetime is two minutes. When `BIND_DPOP` is on, `token_type` is DPoP, `cnf.jkt` is the thumbprint of the caller's DPoP key, and `hops` includes the `dpop` hop. When it is off, `token_type` is Bearer and there is no `dpop` hop.

Refusal is HTTP 400, `invalid_grant`, with `error_description`. An assertion with no group, a missing actor, a wrong audience, a subject that is not a person id, an app-only token, or a token that was already exchanged stops here. A second program may present that exchanged token as `subject_token`. The new token keeps the person as `sub` and nests the prior actor. A third hop returns `delegation depth exceeded`. The same actor returns `actor is already in the delegation chain`. OpenFGA stopping the person or the program also stops here, and that refusal is written to the audit file. Bob's line is that write. Every exchanged token has a `jti`.

`POST /mcp` is JSON-RPC. `initialize` does not check either token. The server name in the result is `syndic`, version 0.4.0. `tools/list` and `tools/call` require both headers. When `BIND_DPOP` is on, they also require the proof:

| Header | What it is |
|--------|------------|
| `Authorization` | When `BIND_DPOP` is on, `DPoP` and the exchanged token. When it is off, `Bearer` and the exchanged token. Audience `syndic` |
| `DPoP` | Required when `BIND_DPOP` is on. A fresh proof for `POST /mcp`. It carries `ath`, the hash of that token, and it is signed by the key named in `cnf.jkt` |
| `X-Workload-SVID` | A fresh SPIFFE JWT, audience `pay-gateway`, or, when `WORKLOAD_ISSUER` is set, a projected service-account token for that audience. Its subject has to equal `act.sub` |

A missing header or a token that is not on-behalf-of is HTTP 403.

`search_policy` takes `query`, required, at most 500 characters, and `rule`, optional. The result has `passages`, `authorization`, `payroll_opened` false, `rule_id`, `rule_version`, `user`, and `role`. An empty passage list also has `reason`, the decline sentence. One passage has `source`, `version`, `tool`, `record`, `argument`, and `text`. Vault is not called.

`match_invoice` takes `invoice_id`, an integer of 1 or more. `match_receipt` takes `receipt_id`, the same way. `tools/list` builds those schemas from the connector, so a new rule's argument name comes from the connector it names. A found row returns the connector's fields, `payable`, `reasons`, `cite`, `rule_id`, `rule_version`, `found` true, `on_behalf_of`, `db_application_name`, and `authorization`. A missing row returns `found` false, the id that was asked, and `payable` is not evaluated. The credential is revoked before either of those bodies is built. The body has no role name, lease id, or password.

A match tool also takes `where`, a list of at most eight filters, each `column`, `op`, and `value`. `tools/list` publishes that list as a schema drawn from the connector, with one entry for each identifying column: the column name, the comparisons that column takes, and the type of the value. A text column takes `eq` and `contains` and a string. A number column takes `eq` and a number. A column that decides the answer is not listed. The schema says what the gateway will accept, and the gateway still checks every filter before it builds the query, so an agent that ignores the schema is refused and not obeyed. A caller can build its prompt for the model from `tools/list` alone. [Ownership](./OWNERSHIP.md) says who defines what.

`record_invoice` takes `vendor` and `amount`. `po_id` and `invoice_id` are optional. The first call, with no `approval_id`, returns `pending` true, `recorded` false, `approval_id`, `expires_in` 120, `digest`, and the coerced fields. Vault is not called. The second call sends that `approval_id`. A denied call also sends `deny` true. After approval the result has `recorded`, the stored fields, `on_behalf_of`, `db_application_name`, `authorization`, and `reason` when the ledger refused the row. `payable` is not in that result. The audit line says `payable` is `not evaluated`. A second use of the same `jti` returns `this write token was already used`.

`list_decisions` takes no arguments. It returns the audit lines. If an error line recorded `lease_id`, that field is removed before the result is sent.

The lab ask screen is `POST /api/ask` on port 8787.

| Field | What the lab accepts |
|-------|----------------------|
| `user` | A person id in `policy/users.yaml`. Anything else is HTTP 400, `unknown person` |
| `role` | A group named in that file. Empty uses the person's first group |
| `rule` | A loaded rule id, `ap.pay` or `ap.receive`. Empty or unknown is HTTP 400, `unknown rule` |
| `question` | Required, at most 500 characters |

The body that comes back is the sheet: `headline`, `payable` as the words `true`, `false`, `not evaluated`, or `not reached`, `person`, `group`, `agent`, `facts`, `clause`, `explanation`, `model_error`, `authorization`, `ledger`, `asked`, and `hops`. Invoice facts are vendor, amount, purchase order, and remaining. Receipt facts are purchase order, quantity, and ordered. A receipt with no purchase order shows purchase order `none`.

Record is `POST /api/record` on port 8787, with the sentence in `prompt`. The person on that call is Alice. The policy screen does not change it. The body that comes back includes `hops`, the check list for that call. Approve, deny, and replay return the same list, continued through that second call.

The ask screen also serves `GET /api/people`. The body has `users`, each with `id` and `group` in file order, and `roles`, the group names in the order they first appear. `POST /api/people/reload` reads `policy/users.yaml` again and swaps that directory in memory. `POST /api/rules/reload` does the same for the ask screen's copy of the rules. Both discard the body. A file that does not load is HTTP 400 and the previous copy stays.

The gateway serves `POST /rules/reload` the same way. It reads `RULES_DIR`, refuses a file whose fixtures disagree or whose text contains the payroll canary, and only then replaces the in-memory rules. A bad file does not stop the process.

The policy process is port 8789. The lab menu does not send the browser there. It forwards `/policy/` on port 8787 to that process. `GET /health` returns `status` ok. `GET /api/state` returns the lab login, the connectors and their fields, the condition ops, the hit policies, the relations, the published rules, the rule drafts, the tuples, any tuple draft, a drift warning when the store and `policy/tuples.yaml` differ, the user file, any user draft, the assertion lines, and the model. The model object has the running model id, the error if that id could not be read, the file `model/authorization-model.json`, and the proposal if `model/proposed.json` exists. From the menu, those calls are `/policy/api/state` and `/policy/api/rules/save`.

Every change is a POST. The JSON has `person`, one of `controller`, `openfga`, or `auditor`. A rule save or submit also has `rule`. A rule reject or publish has `id`. A user save or submit has `users`, a list of `id` and `group`. A tuple save or submit has `tuples`, a list of `user`, `relation`, and `object`. A model save has `model`, the authorization model as JSON. Check and Use on next start send only `person`.

| Call | Who | What it writes | What stays unchanged |
|------|-----|----------------|----------------------|
| `POST /api/rules/save` | controller | `policy/drafts/rules/<id>.json`, status `draft` | `rules/`, both running processes |
| `POST /api/rules/submit` | controller | The same file, status `pending_review`, after the fixtures pass | `rules/`, both running processes |
| `POST /api/rules/reject` | auditor | That draft's status back to `draft` | The published YAML |
| `POST /api/rules/publish` | auditor | `rules/<id>.yaml`, then both reloads. The draft is removed | The previous YAML, if the gateway reload fails |
| `POST /api/users/save` | openfga | `policy/drafts/users.json`, status `draft` | The store, both files, the ask screen |
| `POST /api/users/submit` | openfga | The same file, status `pending_review` | The store, both files, the ask screen |
| `POST /api/users/reject` | openfga | That draft's status back to `draft` | The store and both files |
| `POST /api/users/publish` | openfga | The member tuples, `policy/tuples.yaml`, `policy/users.yaml`, the live store, then the ask-screen reload. The draft is removed | All of those, if an assertion fails |
| `POST /api/tuples/save` | openfga | `policy/drafts/tuples.json`, status `draft` | The live store |
| `POST /api/tuples/submit` | openfga | The same file, status `pending_review` | The live store |
| `POST /api/tuples/reject` | openfga | That draft's status back to `draft` | The live store |
| `POST /api/tuples/publish` | openfga | The live store, `policy/tuples.yaml`, `policy/users.yaml` from the member rows, then the ask-screen reload. The draft is removed | All of those, if an assertion fails |
| `POST /api/model/save` | openfga | `model/proposed.json` | The running model id |
| `POST /api/model/check` | openfga | Nothing. The checks run on `syndic-review`, which is deleted | The running model id |
| `POST /api/model/stage` | openfga | `model/authorization-model.json`, after the checks pass | The running model id and `.state/fga.env` |

A wrong person, a missing draft, or a check that failed is HTTP 400 with `error`. The status text on the page is the `status` field of a 200.

## Configuration

The gateway reads these variables. `VAULT_ADDR` has no default: the process cannot start without it. The person token needs `IDP_JWT_SECRET` or `IDP_ISSUER`. The exchanged token is signed with the key at `OBO_KEY_PATH`. `conf/gateway.env.example` lists the names.

Two directories fill that list in.

`conf/demo/` is the laptop. Compose loads `gateway.env` for the gateway, `web.env` for the demo page, and `publish.env` for the policy process. `.state/fga.env` still supplies `FGA_STORE_ID` and `FGA_MODEL_ID` after install, and it overrides the demo file. The HMAC keys in the demo files exist only for this laptop. `conf/demo/check.yaml` is the operator check with those same container addresses written out.

`conf/real/` is the same files with your addresses left blank. Fill `gateway.env` and pass it to the gateway process. Fill `publish.env` for the Rules process. Fill `web.env` only while the demo page is still showing the questions. When your agent takes those calls, that process stays off. `conf/real/check.yaml` uses `tuples: store`, because your directory writes OpenFGA. The lab allow and deny list still runs until you set `expect`. The database password is in neither directory. Vault mints it.

| Variable | Plain meaning | When it is unset |
|----------|----------------|------------------|
| `VAULT_ADDR` | Where the gateway logs in for the database role | The process cannot start |
| `FGA_API_URL` | Where OpenFGA answers checks. `install` on the lab host uses `http://127.0.0.1:8090` unless this is set | `http://openfga:8080` inside the gateway |
| `FGA_STORE_ID` | The store `install` created | Checks fail |
| `FGA_MODEL_ID` | The model written into that store | Checks fail |
| `PGHOST`, `PGPORT`, `PGDATABASE` | The ledger the minted role connects to. The username and password come from Vault for that one use | `postgres`, `5432`, `payables` |
| `IDP_JWT_SECRET` | The HMAC key for the lab person assertion. Leave this unset when `IDP_ISSUER` is set | The process cannot start unless `IDP_ISSUER` is set |
| `IDP_ISSUER` | The issuer whose keys verify the person's token. The lab leaves this unset | The lab HMAC path is used |
| `IDP_JWKS_URL` | The issuer JWKS or discovery document | `{IDP_ISSUER}/.well-known/openid-configuration` |
| `IDP_AUDIENCE` | Audience required on the person's token | `GATEWAY_AUDIENCE` |
| `OBO_KEY_PATH` | Private key for the exchanged token. `GET /oauth/jwks` is the public key | `/opt/app/state/obo-private.pem`, written on first start |
| `WORKLOAD_ISSUER` | Issuer of a projected service-account token | Only a SPIFFE JWT is accepted |
| `WORKLOAD_JWKS_URL` | Keys for that issuer | Required with the issuer when the keys are fetched |
| `WORKLOAD_JWKS_PATH` | A file of those keys | Required with the issuer when the keys are on disk |
| `SPIRE_SOCKET` | The workload API the process uses to fetch a JWT-SVID | `/opt/spire/sockets/agent/api.sock` |
| `JWKS_PATH` | SPIRE's JWT public keys. The gateway uses them to verify the agent's workload JWT | `/opt/app/state/jwks.json` |
| `RULES_DIR` | The directory of YAML rules. Publish writes a file here and the gateway reloads it | `/opt/app/rules` |
| `POLICY_DIR` | The directory of `tuples.yaml`, `users.yaml`, and the drafts. The ask screen reads `users.yaml` from here | `/opt/app/policy` beside the application |
| `AUDIT_PATH` | The decision log | `/opt/app/state/audit.jsonl` |
| `ROLE_PATH` | The operator's note of the last database role name. The caller does not see this name | `/opt/app/state/last_role.txt` |
| `PAYROLL_PATH` | The payroll memo, read at startup for the canary | `/opt/app/corpus/payroll/staff-pay.md` |
| `TRUST_DOMAIN` | The SPIFFE trust domain | `syndic.example` |
| `GATEWAY_AUDIENCE` | Audience of the person's assertion and the agent's workload JWT | `pay-gateway` |
| `RESOURCE_AUDIENCE` | Audience of the exchanged token. The tools require this | `syndic` |
| `VAULT_AUDIENCE` | Audience of the gateway's own workload JWT at Vault | `vault.syndic.example` |
| `GATEWAY_SPIFFE_ID` | The SPIFFE ID Vault accepts | `spiffe://syndic.example/workload/pay-gateway` |
| `VAULT_RECORD_ROLE` | The Vault database role for `record_invoice` | `ap-invoice-record` |

The match role names are not environment variables. `ap-invoice-match` and `ap-receipt-match` live on the connectors. Changing the YAML does not point a rule at a different Vault role. The connector does.

`RESOURCE_AUDIENCE` is written twice on the laptop. `conf/demo/web.env` is loaded by the Ask agent, which requests that audience at `POST /oauth/token`. `conf/demo/gateway.env` is loaded by the gateway, which issues the exchanged token with that audience and later requires it at `POST /mcp`. The two files carry the same value. The gateway does not read `web.env`.

`install` also reads `FGA_MODEL_PATH` and `FGA_ENV_FILE`. Unset, the model path is `model/authorization-model.json` beside the application, and the env file is `.state/fga.env`. `install` reads `policy/tuples.yaml`. It does not read `policy/users.yaml`.

The lab screen also reads `GATEWAY_URL` (default `http://gateway:9090`), `OLLAMA_URL` (default `http://host.docker.internal:11434`), `OLLAMA_CHAT_MODEL` (default `qwen2.5:7b`), `IDP_JWT_SECRET`, and `VAULT_RECORD_ROLE` (default `ap-invoice-record`). It writes its own copy of each question to `DECISIONS_PATH`, default `/opt/app/state/decisions.jsonl`. It reads the user file from `POLICY_DIR`.

The policy screen reads `GATEWAY_URL` (default `http://gateway:9090`), `WEB_URL` (default `http://web:8787`), `FGA_API_URL` (default `http://127.0.0.1:8090`), `RULES_DIR`, `POLICY_DIR`, `FGA_MODEL_PATH`, `PROPOSED_MODEL_PATH` (default `proposed.json` beside the model file), `PAYROLL_PATH`, and `FGA_STORE_ID` and `FGA_MODEL_ID` from `.state/fga.env`. `TUPLES_PATH` and `USERS_PATH` override the two YAML files. Unset, they are `tuples.yaml` and `users.yaml` inside `POLICY_DIR`.

## What this still does not do

Paying the vendor stays with the ERP. The screen records a decision. It does not send money.

A new question about a connector the gateway already has is another rule on the policy screen, with its own `tool` name, `record`, and `corpus`, plus the OpenFGA tuples for the people and the program. Publishing the rule does not write those tuples. A new kind of row is a connector file in `CONNECTORS_DIR`: one `SELECT`, the identifying columns, the decision columns, an argument name, and a Vault role that can read only the tables that query uses. Startup checks that the rule's fields are fields that connector returns. The caller still cannot send SQL. The Rules tab does not add a connector. The Vault grant for the new role is still made in Vault. On the laptop, `./scripts/demo/add_all.sh` makes that grant, writes the tuples, and writes a name-present rule for a vehicle, a warehouse, and a contract. The account is in [Demo entities](./NEW_MODEL.md#demo-entities).

The clause is chosen by the words on the rule, not by an embedding index. `payable` is yes or no. There is no escalate.

If `match_invoice`, `match_receipt`, or a record tool throws after Vault has minted the role, the gateway tries to revoke that lease before it writes the error line, including the lease id. If that revoke itself fails, or the process is killed between the mint and the revoke, the role lives until the two-minute TTL. A successful call still revokes before the result is built.

The audit file is signed JSON lines. Each line holds a hash of the line before it. `GET /audit/jwks` is the public key. The Vault login role name `pay-gateway` is fixed in the gateway code. The lab policy on `sys/leases/revoke` is wider than a policy you would ship. The lab identity provider is a shared HMAC secret. When `IDP_ISSUER` is set, the gateway checks that issuer, the audience, the expiry, and the signature, and it refuses HMAC and `alg: none`. On 19 Dec 2026 this laptop exchanged one Microsoft Entra access token on that path. On 20 Dec 2026 this laptop exchanged one Okta access token on that path. The Ask page still signs HMAC unless Ask login is configured. The agent obtains the person's token. The gateway verifies it. The policy screen's person menu is that same lab. It does not create a password, a SPIFFE ID, or a login a customer's identity provider would recognize. Adding a person writes a membership and a row the ask screen can offer. How the rest of the lab is replaced is in [Product](./PRODUCT.md#replacing-the-lab).

Ask, Record, and Decisions share one process. Decisions always exchanges as `auditor`, group `access`. Record always records as Alice. A person added on the Users tab is offered on Ask. Record still posts as Alice.

An authorization-model change staged for the next install is not the model the running gateway evaluates. The gateway keeps sending the model id it was created with.

## Optional binding: DPoP on a read, and a step-up stamp on a write

The default lab turns DPoP on. `conf/demo/gateway.env` and `conf/demo/web.env` set `BIND_DPOP=1` and `GATEWAY_HTTP_URL=http://gateway:9090`. Ask, Record, the planner hop, and `./scripts/review/all.sh` send a DPoP proof. The sequence under a question names that bind at exchange: the gateway bound the token to the DPoP key. Step-up on a write stays off. That proof is a separate script. It turns `BIND_STEP_UP` on, runs the checks, then puts `conf/demo/gateway.env` back and restarts the gateway.

### Two versions of the exchanged token

`BIND_DPOP` is the switch. On, the gateway requires a DPoP proof at exchange and again on each tool call, and it binds the token to the caller's key. Off, the exchanged token is a bearer token. The lab clients follow the same variable: they send a proof only when binding is on.

```bash
./scripts/bind-dpop.sh status
./scripts/bind-dpop.sh off
./scripts/bind-dpop.sh on
```

The script writes both lab env files and recreates gateway, planner, and web. On 31 Dec 2026 Alice's Northwind 9800 question drew 40 hops with binding on, and hop 10 was the bind. The same question drew 39 hops with binding off, and the sequence had no `dpop` hop. The planner question drew 54 hops with binding on and 52 hops with binding off. `./examples/dpop-mcp/run.sh` needs binding on.

The commands are in [Demo: two versions](./DEMO.md#two-versions-dpop-on-and-off), [Demo: DPoP binding](./DEMO.md#dpop-binding-example), and [Demo: step-up on a write](./DEMO.md#step-up-on-a-write). The short READMEs are [DPoP binding](../examples/dpop-mcp/README.md) and [step-up on write](../examples/step-up-record/README.md).

### Why a bearer token is not enough

A bearer token is a string. Whoever holds `Authorization: Bearer` and a matching workload JWT can call `POST /mcp` until the two minutes expire. The gateway already refuses a bare person token at the tools. It requires the exchanged token and a workload JWT whose subject matches `act`. That stops one program from replaying another program's token. It does not stop someone who stole both strings from repeating a read until those two minutes run out.

DPoP is Demonstrating Proof-of-Possession, RFC 9449. It binds that exchanged token to a key pair. The caller keeps the private key. At token exchange, and again on each tool call, the caller sends a short signed proof in the `DPoP` header. The proof names the HTTP method, the URL, the time, and a fresh id. On a tool call it also carries `ath`, the hash of the access token. The gateway checks the signature, then checks that the proof key is the key named in the token as `cnf.jkt`. The token type on the wire is `DPoP`, and the call uses `Authorization: DPoP`. A copied token without that private key does not open the door.

### What the DPoP example does

Start the lab, then run `./examples/dpop-mcp/run.sh`. Binding is already on. The script mounts `examples/dpop-mcp` into the web container and runs the bound client with the AP agent's SPIFFE JWT. Ask uses the same binding: the lab page sends a DPoP proof on exchange and on each tool call.

The client makes an RSA key. At `POST /oauth/token` it sends a DPoP proof for that method and that URL. The gateway writes the key thumbprint into `cnf.jkt` and returns token type `DPoP`. The later `match_invoice` call sends `Authorization: DPoP`, a new proof whose `ath` is the hash of that token, and the usual `X-Workload-SVID`. The gateway checks the method, the URL, the hash, the unused proof id, and that the proof key is the same key named in the token. Alice's Northwind 9800 question still returns `Pay invoice 4411`.

The same script then tries two refusals. An exchange with no DPoP proof is refused. A bound token presented with a proof from a different key is refused, because the thumbprint does not match `cnf.jkt`. The workload JWT is still required.

A pass prints `RESULT allow Pay invoice 4411 DPoP bound`, then `RESULT refused exchange without DPoP ok`, then `RESULT refused mcp with a different DPoP key ok`, then `PASS`. That terminal output is the pass or fail of the script. The lasting record is the audit file, described below. Ask still shows the bound call: the sequence names the DPoP bind at exchange. After `PASS`, binding stays on. The next Ask is a DPoP call again.

This example does not prove that Entra or Okta issued a DPoP-bound token. If malware sits inside the agent process, it can still use the private key that process holds. Binding shrinks the replay of a stolen token string. Workload identity stays. A write still waits for Approve.

### Why Approve is not yet a person proof

A write waits. The first `record_invoice` returns pending. Approve sends the approval id back on the same agent path. The gateway binds the person, the actor, the tool, the field digest, and the write-token id. It does not yet take a fresh proof from the identity provider that the person stepped up. The click is not a second identity-provider event. The future step is a real Entra or Okta challenge on Approve. [Product](./PRODUCT.md#future-steps) is that list. [Free Entra and Okta licenses](./PRODUCT.md#free-entra-and-okta-licenses) says what a Free tenant and an Integrator Free Plan org can prove.

RFC 9470 is the OAuth 2.0 Step Up Authentication Challenge Protocol. A login token says the person signed in. A write can ask for a stronger or fresher proof of that same person. The resource answers HTTP 401 with `insufficient_user_authentication`, and it names the authentication context it needs (`acr_values`) and how recent that authentication must be (`max_age`). The client sends the person back to the identity provider. After that check, the new token carries `acr`, the authentication context, `amr`, the methods used, and `auth_time`. RFC 8176 names those method values, including `mfa`. The resource accepts the call only when that proof is present. CIBA is a different flow: the client asks the identity provider to reach the person on another device.

In production the lab stamp is gone. Entra or Okta issues the proof. On Approve the gateway is the RFC 9470 resource. If Alice's current access token is only the earlier login, the gateway returns that 401. The Ask screen sends Alice to the identity provider. She completes MFA there. The provider issues a new access token signed with its own keys. The gateway verifies the signature against the provider JWKS, the same check it already uses for the login token, and reads `acr`, `amr`, and `auth_time`. The pending approval stays bound to Alice, the program, the fields, and the write-token id. There is no shared `STEP_UP_SECRET` and no second stamp. A production identity-provider token names the person and the authentication event. The approval id stays on the gateway's pending record.

### What the step-up example does

Start the lab, then run `./examples/step-up-record/run.sh`. The script writes `BIND_STEP_UP=1` and `STEP_UP_SECRET=lab-step-up-secret` into `conf/demo/gateway.env`. It starts one extra container, `syndic-mock-stepup-1`, from `examples/step-up-record/compose.yml`. That container is a small HTTP stand-in on port 8791. It is not part of the default compose file. `docker compose ps` after bootstrap does not list it, because bootstrap never starts it.

The first `record_invoice` still returns pending. The client then asks the mock for a stamp that names Alice and that approval id. The mock signs a short-lived HMAC token with `sub`, `approval_id`, `acr` `step-up`, and `amr` containing `mfa`. Those are the two claims RFC 9470 expects on the later token. The approving call has to carry that stamp as `step_up_token`. The gateway checks the person and the approval id, then takes the approval, mints the Vault role, inserts the row, and revokes the role.

The same script then tries three refusals. Approve with no stamp is refused. A stamp that names Bob is refused. A stamp for a different approval id is refused. The write token is still single use.

A pass prints `RESULT allow invoice recorded with step-up`, then `RESULT refused approve without step-up ok`, then `RESULT refused step-up for another person or approval ok`, then `PASS`. That terminal output is the pass or fail of the script. The lasting record is the audit file, described below. The Record screen will not show it. Record still posts Approve without a stamp, and after the script restores the lab that Approve still writes the row.

When the script ends, it puts `gateway.env` back, removes `syndic-mock-stepup-1`, and restarts the gateway and the web process. That is why `syndic-mock-stepup-1` is not in Docker after `PASS`. The container existed only while the example was running. Leaving it up would leave a lab stamp issuer beside a gateway that no longer requires the stamp. `docker compose ps` after the run lists the usual lab containers only: gateway, web, planner, publish, SPIRE, Vault, Postgres, and OpenFGA.

This example does not prove Entra Conditional Access or a person at a second device. The stamp is a lab stand-in with a shared secret. The agent can ask the stand-in for a stamp. The gateway also skips the RFC 9470 challenge: it does not return `insufficient_user_authentication`, and it does not send the client back to the identity provider. The lab only shows the hook: Approve waits for a stamp that names this person and this approval id, with `acr` and `amr`.

While the step-up script is running, `docker compose ps` lists `syndic-mock-stepup-1` beside the usual lab containers. That is the only moment the container exists. After `PASS`, look at Docker again: the mock is gone, `conf/demo/gateway.env` has no `BIND_STEP_UP`, and Ask and Record are back on the default path.

### Where the trace is, besides the scripts

The scripts print `RESULT` and `PASS`. Those lines leave with the terminal scrollback. The lasting record is the gateway audit file, `.state/audit.jsonl` on the laptop, which is `/opt/app/state/audit.jsonl` inside the gateway. Every allowed tool call and every refusal appends one signed JSON line. `./scripts/bootstrap.sh` deletes `.state/`, so a new bootstrap starts a new file and the line numbers start again.

Ask shows the `dpop` hop on a bound question. The example clients still call the gateway from inside the web container. They do not go through the page. Decisions shows `.state/decisions.jsonl`, the screen's own copy of each Ask question. The DPoP and step-up clients never write that file. `list_decisions` can read the gateway audit, and the Decisions tab still draws the screen file.

While the lab is up, `docker compose logs gateway` also prints the refusals: `exchange refused: DPoP proof is required`, `block: DPoP proof key does not match the token`, `block: step-up token is required`, and the matching person and approval refusals. After `./scripts/down.sh` those container logs are gone. The audit file stays on disk until the next bootstrap.

To list only the DPoP and step-up lines:

```bash
python3 - <<'PY'
import json
from pathlib import Path
for i, line in enumerate(Path(".state/audit.jsonl").read_text().splitlines(), 1):
    rec = json.loads(line)
    hops = [h.get("hop") for h in rec.get("hops") or []]
    blob = json.dumps(rec).lower()
    if "dpop" in blob or "step-up" in blob or "dpop" in hops or "step-up" in hops:
        print(i, rec.get("tool"), rec.get("decision"), rec.get("reason") or rec.get("authorization"), hops)
PY
```

On 28 Dec 2026 this laptop ran bootstrap, then the zero-secret example, then DPoP, then step-up. The filter printed six lines:

| Line | Tool | Decision | What it is |
|------|------|----------|------------|
| 6 | `console` | block | DPoP exchange with no proof. Last hop `dpop` deny, `DPoP proof is required` |
| 7 | empty | block | Bound token with a proof from a different key. `DPoP proof key does not match the token` |
| 9 | `record_invoice` | allow | Approve with a matching stamp. Hop `step-up` allow. Invoice 4733 written |
| 11 | `record_invoice` | block | Approve with no stamp. `step-up token is required` |
| 14 | `record_invoice` | block | Stamp named Bob. `step-up token does not name this person` |
| 15 | `record_invoice` | block | Stamp for a different approval id. `step-up token does not bind this approval` |

The successful DPoP read is the `match_invoice` allow just before line 6, invoice 4411. That line has no `dpop` hop. The DPoP check ran at the MCP door, before the tool, and a successful tool line keeps the usual hops: OpenFGA, SPIRE, Vault, ledger, rule. The filter above skips that allow, because the line itself does not say DPoP.

The pending `record_invoice` lines just before each step-up Approve also stay off that filter. The first write waits. Step-up is checked only on the approving call, so a pending line has an `approval` hop and no `step-up` hop.

A successful DPoP exchange writes no audit line. The gateway prints `exchanged sub=alice …` on its log. The two DPoP refusals are the audit lines that name the binding. A successful step-up Approve does write the `step-up` allow hop onto the `record_invoice` line.
