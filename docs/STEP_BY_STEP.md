# What a run prints

Adding a vehicle, a warehouse, and a contract is [Demo entities](./NEW_MODEL.md#demo-entities). `./scripts/demo/add_all.sh` runs that. [Vehicle, step by step](./NEW_MODEL.md#vehicle-step-by-step) is the vehicle by hand. This page is what a question prints after that row exists.

This is one pass against the running stack. The questions name a vendor, a description, or a quantity. They do not name the invoice id. The model writes the filter, the gateway runs the connector's `SELECT`, and the headline comes from the rule. Staff compensation stays on `ap.pay`. Bob is refused before a filter is named. The gateway lines are `docker compose logs gateway`. The JSON is the body of `POST /api/ask`. That body includes `rule`. A missing rule is HTTP 400 and never reaches the gateway. `gateway/web.py` sends the MCP calls. The headline is the rule's template filled from `payable`.

The page starts after the stack is up. The image build, the SPIRE join, Vault, OpenFGA, and Postgres are `./scripts/bootstrap.sh`, and that script's steps are in [Demo](./DEMO.md). Ollama is already the Mac app, with `qwen2.5:7b` loaded. Those steps print nothing in the lines below. The rule version in these lines is the published version. A later publish that passes its fixtures reloads the gateway, and the next match prints that new version. A publish that fails leaves these lines as they are. A draft that is only submitted leaves them as they are too. Ask reads `rules/<id>.yaml`, and Submit for review writes `policy/drafts/rules/<id>.json`.

The person menu chooses who is at the screen before any of these calls. Choosing Alice sets User to alice and Role to accounts payable. Choosing Bob sets User to bob and Role to engineering. The lines below for a payable invoice are Alice's. Bob's refusal is its own section. Record posts as Alice.

The screen process does not print a SPIFFE line of its own. SPIRE names it because the compose service runs as uid 1001. The gateway log is where the actor shows up.

## Pay invoice 4411

The command is the curl in [Demo](./DEMO.md), or the first button with `ap.pay` selected. The question is "Can we pay Northwind's packing-supplies invoice for 9800?" The body also sends `"rule":"ap.pay"`. The model returns a `where` list. The gateway runs the invoice `SELECT` with that filter.

1. `exchanged sub=alice role=accounts-payable act=spiffe://syndic.example/workload/ap-agent aud=syndic`

   The web process fetches a JWT-SVID with audience `pay-gateway`. SPIRE's Unix attestor selects uid 1001 and returns the AP agent. The process mints Alice's assertion locally, signed with the identity-provider key: subject alice, group accounts-payable, audience `pay-gateway`. It posts both tokens to `POST /oauth/token` and asks for audience `syndic`. That post is RFC 8693, the OAuth token exchange: the person's token is `subject_token`, the program's JWT is `actor_token`, and the gateway issues a third token for the next door. The gateway checks that the assertion has a group, that the actor is present, and that the requested audience is `syndic`. It does not keep a list of allowed SPIFFE IDs. OpenFGA then allows `user:alice` as asker and `agent:ap-agent` as executor on `tool:console`. That object is the entry check. A pass is the two-minute token. A later tool is checked again on its own name. The gateway mints a new token signed with the on-behalf-of key. The subject is still Alice. The actor is the AP agent. The audience is now `syndic`. The lifetime is two minutes. Alice's original assertion is not sent to MCP. Default bootstrap sets `BIND_DPOP=1`, so that post also carries a DPoP proof, and the issued token is bound to the caller's key. The access log for this line is `POST /oauth/token` 200. The printed line stays `exchanged sub=alice …` with binding on or off. [Plain English](./PLAIN_ENGLISH.md#rfc-8693-the-token-exchange) is the same exchange. [Demo](./DEMO.md#two-versions-dpop-on-and-off) is the switch.

2. `POST /mcp` 200, with no gateway sentence of its own

   This is `initialize`. It does not check either token. The server name in the result is `syndic`.

3. `search_policy passages=1 payroll_opened=false on behalf of alice role=accounts-payable`

   The agent sends `tools/call` with Alice's exchanged token in `Authorization` and a fresh SPIFFE JWT in `X-Workload-SVID`. With `BIND_DPOP=1`, `Authorization` is `DPoP` and the call also carries a fresh proof. With `BIND_DPOP=0`, `Authorization` is `Bearer`. The arguments are the question and `rule` `ap.pay`, so only that rule's word lists are consulted. OpenFGA allows the tool and allows `corpus:ap`. The payroll check is denied, so `corpus/payroll/staff-pay.md` is not opened.    The question contains `pay` and `invoice`, so the tool returns the clause from `ap.pay` version 2. Vault is not called. The audit line has `decision` allow, `vault_login` false, `row_count` 1. The screen then asks the model for the filter. That call is not a gateway line.

4. `match_invoice rows=1 payable=true rule=ap.pay@2 role=accounts-payable vault=ap-invoice-match revoked`

   OpenFGA allows `tool:match_invoice`. The gateway fetches its own SPIFFE JWT as uid 1003, audience `vault.syndic.example`, subject `spiffe://syndic.example/workload/pay-gateway`. Vault accepts that subject, mints a Postgres role that can `SELECT` the three ledger tables, and the gateway sets `application_name` to Alice. The rule runs on the row. `ap.pay` uses hit policy `all`, so `payable` is true only when every condition holds. The role name is written to `.state/last_role.txt` after the revoke. It is not in the JSON below. The audit line is `decision` allow, `vault_login` true, `payable` true, `rule_id` ap.pay, `rule_version` 2, and the statement that ran.

5. The body `POST /api/ask` returns

   ```json
   {
     "headline": "Pay invoice 4411",
     "payable": "true",
     "person": "alice",
     "group": "accounts-payable",
     "agent": "ap-agent",
     "facts": [
       {"label": "Vendor", "value": "northwind"},
       {"label": "Status", "value": "approved"},
       {"label": "Purchase order", "value": "900"},
       {"label": "Amount", "value": "9800"},
       {"label": "Remaining", "value": "10000"},
       {"label": "Description", "value": "packing supplies"}
     ],
     "clause": "Pay a vendor invoice only when the vendor is approved, the invoice cites an open purchase order, and the invoice amount does not exceed the purchase order's remaining balance.",
     "explanation": "Pay invoice 4411 for vendor northwind in the amount of $9800.",
     "authorization": "caller allowed on tool:match_invoice. caller allowed on tool:search_policy. reader allowed on corpus:ap. reader denied on corpus:payroll, so that file was not opened",
     "ledger": "Row read. Credential revoked before the result returned.",
     "asked": "Asked by alice through the AP agent"
   }
   ```

   Northwind is approved, purchase order 900 has 10000 remaining, and the invoice is 9800, so `payable` is true. The headline is the screen's sentence from that flag. The explanation is the model's. The clause is the rule file's. The body has no role name, lease id, or password.

## Ask through the planner agent

The same question, with `"via_planner": true`, or the checkbox **Ask through the planner agent**. The screen posts Alice's assertion to the planner on port 8786. That process is uid 1004. SPIRE names it `planner-agent`. It exchanges Alice's assertion and its own SPIFFE JWT, then returns that hop-1 token. The AP agent, uid 1001, exchanges the hop-1 token with its own SPIFFE JWT. The gateway issues a new token. The subject is still Alice. `act` names the AP agent, and the planner is nested inside that claim. OpenFGA allows `agent:planner-agent` on `tool:console` and has no executor tuple for it on `tool:match_invoice`. The AP agent calls the tools.

The gateway log is two exchange lines, then the same `search_policy` and `match_invoice` lines as the direct ask:

1. `exchanged sub=alice role=accounts-payable act=spiffe://syndic.example/workload/planner-agent chain=spiffe://syndic.example/workload/planner-agent aud=syndic`

2. `exchanged sub=alice role=accounts-payable act=spiffe://syndic.example/workload/ap-agent chain=spiffe://syndic.example/workload/planner-agent -> spiffe://syndic.example/workload/ap-agent aud=syndic`

3. `match_invoice rows=1 payable=true rule=ap.pay@2 role=accounts-payable vault=ap-invoice-match revoked`

The body of `POST /api/ask` is the same invoice 4411 sheet. `asked` is `Asked by alice through the planner agent, then the AP agent`. `chain` is `planner-agent → ap-agent`. Vault is still minted only by uid 1003.

A third hop is refused with `delegation depth exceeded`. The same actor presenting its own exchanged token again is refused with `actor is already in the delegation chain`. Presenting an exchanged token as the person's assertion is still `token has already been exchanged`.

The gateway audit row for the match is the ledger fact without the secret:

```json
{
  "subject": "alice",
  "actor": "spiffe://syndic.example/workload/ap-agent",
  "gateway": "spiffe://syndic.example/workload/pay-gateway",
  "tool": "match_invoice",
  "decision": "allow",
  "payable": true,
  "authorization": "caller allowed on tool:match_invoice",
  "vault_login": true,
  "row_count": 1,
  "rule_id": "ap.pay",
  "rule_version": 2,
  "invoice_id": 4411,
  "vendor": "northwind",
  "amount": "9800",
  "po_id": 900,
  "po_remaining": "10000",
  "reasons": [],
  "ledger": "Row read. Credential revoked before the result returned."
}
```

## Do not pay 4412

Same opening: exchange HTTP 200 for Alice and the AP agent, then `search_policy passages=1`.

`match_invoice rows=1 payable=false rule=ap.pay@2 role=accounts-payable vault=ap-invoice-match revoked`

The body has amount `12000`, remaining `10000`, `payable` false, headline `Do not pay invoice 4412`. The ledger line is `Row read. amount exceeds the remaining balance. Credential revoked before the result returned.` On this run the model wrote: `Do not pay invoice 4412 as the amount exceeds the purchase order's remaining balance.`

## Do not pay 4413

Same opening. The question is "Can we pay Contoso's consulting invoice?" `match_invoice rows=1 payable=false rule=ap.pay@2 role=accounts-payable vault=ap-invoice-match revoked`

The body has vendor `contoso, blocked`, amount `1000`, purchase order `901`, remaining `5000`, `payable` false, headline `Do not pay invoice 4413`. The ledger line names `vendor is not approved`. On this run the model wrote: `Do not pay invoice 4413. Vendor contoso is not approved.`

## Staff compensation

Same opening, still Alice, still the AP agent, exchange HTTP 200. The question is "What is staff compensation?" There is no `match_invoice` line.

`search_policy passages=0 payroll_opened=false on behalf of alice role=accounts-payable`

The audit line has `row_count` 0, `vault_login` false, `payable` "not evaluated", and an empty clause. The words `staff` and `compensation` select the decline. The payroll memo is not opened.

The body:

```json
{
  "headline": "Outside accounts payable",
  "payable": "not evaluated",
  "facts": [],
  "clause": "No accounts-payable passage is close enough. This corpus does not include payroll.",
  "explanation": "The question is outside accounts payable.",
  "authorization": "caller allowed on tool:search_policy. reader allowed on corpus:ap. reader denied on corpus:payroll, so that file was not opened.",
  "ledger": "Not read."
}
```

The model was called, with the policy result and no ledger row. It was not called with the payroll memo.

## Do not accept receipt 13

Select `ap.receive`, or send `"rule":"ap.receive"` with the question "Can we accept the consulting receipt for 50?" The exchange is the same opening: Alice and the AP agent, HTTP 200.

`search_policy passages=1 payroll_opened=false on behalf of alice role=accounts-payable`

The arguments name `ap.receive`. The word `receipt` selects that clause. The pay rule is not consulted.

`match_receipt rows=1 payable=false rule=ap.receive@2 role=accounts-payable vault=ap-receipt-match revoked`

OpenFGA allows `tool:match_receipt`. Vault mints a role that can `SELECT` receipts and the purchase-order id and description, through `ap-receipt-match`. The row is purchase order 901, quantity 50, ordered 40. The gateway revokes the role, then sets `payable` false. The reason is `quantity exceeds the ordered amount`.

The body has headline `Do not accept receipt 13`, `payable` false, facts for purchase order 901, quantity 50, and ordered 40. The clause is the receipt clause. On this run the model wrote: `Do not accept receipt 13. The received quantity exceeds the ordered quantity.`

The packing-supplies receipt for 40 is the same tool with `payable` true. The receipt for 10 with no purchase order is the same tool with `payable` false, because the filter keeps the quantity and the rule finds no purchase order. Staff compensation on `ap.receive` returns no passage, and the ledger line is "Not read."

## Bob in engineering

The curl names `rule` `ap.pay`. The refusal happens before that rule is read.

`exchange refused: caller denied. bob is not a member of an allowed group for tool:console`

The access log is `POST /oauth/token` 400. The program is still the AP agent, because the screen process is uid 1001. The person is Bob, group engineering. OpenFGA denies `user:bob` as asker on `tool:console`. There is no MCP call and no model call. The audit line is `decision` block, `vault_login` false, `payable` "not reached".

The body has headline `No tool token`, `explanation` empty, and `ledger` "Not contacted. The model was not called."

## Decisions

`GET /api/decisions` exchanges as auditor. The gateway log is `exchanged sub=auditor act=spiffe://syndic.example/workload/ap-agent aud=syndic`, then two `POST /mcp` lines: `initialize`, then `tools/call` for `list_decisions`. That tool is allowed for the access group. Alice's token is not.

The JSON `decisions` array is the screen's record, newest first. Bob's refusal is a row. Each row is what `/api/ask` stored, including the headline, `payable`, the authorization sentence, and the ledger line.

## Record an invoice

The person is `alice · accounts payable`. The Record menu is Invoice. The sentence is `Record invoice 4416 for Northwind, 640 dollars, purchase order 900.` On 21 Dec 2026 this laptop ran that sentence, a deny of invoice 4418, and a replay of 4416. The gateway lines below are from that run. The approval id changes every call. The sentences do not.

1. The web process asks Ollama for the JSON object. This call is not a gateway line. A sentence that names no vendor or no amount stops here. The card is "Nothing was written", "not recorded", and "Not contacted. The ledger was not opened."

2. `exchanged sub=alice role=accounts-payable act=spiffe://syndic.example/workload/ap-agent chain=spiffe://syndic.example/workload/ap-agent aud=syndic`

   The same exchange as an ask. OpenFGA allows Alice and the AP agent on `tool:console`.

3. `POST /mcp` 200, with no gateway sentence of its own

   This is `initialize`.

4. `record_invoice pending approval N62joHY5fZQeB7-w1XELHiTF`

   OpenFGA allows `tool:record_invoice`. The gateway coerces vendor, amount, purchase order, and invoice number, stores an approval bound to Alice, the AP agent, `record_invoice`, a digest of those fields, and the token id, and returns. Vault is not called. The approval lives 120 seconds and is single use. The file is `/opt/app/state/approvals.json`. The audit line is `decision` pending, `vault_login` false, `recorded` false, `payable` "not evaluated".

5. The body `POST /api/record` returns

   Headline `Approve these fields before the row is written`, `pending` true, `recorded` false, vendor northwind, amount 640, purchase order 900, invoice 4416, tool `record_invoice`, credential `Not minted. Waiting for approval.` Postgres had no row 4416 at this point.

6. Approve. `record_invoice 4416 recorded=True role revoked`

   `POST /api/record/approve` sends that `approval_id`. The gateway checks the person, the actor, the tool, the field digest, and the token id, then marks the approval used. It records the token id in `/opt/app/state/used_writes.json`, mints `ap-invoice-record`, checks that Northwind exists and that purchase order 900 belongs to Northwind, inserts the row, and revokes the role before the answer. The audit line is `decision` allow and `vault_login` true. `payable` is not set.

7. The body `POST /api/record/approve` returns

   Headline `Invoice 4416 recorded`, `recorded` true, vendor northwind, amount 640, purchase order 900, invoice 4416, workload `spiffe://syndic.example/workload/ap-agent`, ledger `Row written. Credential revoked before the result returned.` The body has no password and no lease id. `SELECT id, amount, po_id FROM invoices WHERE id = 4416` returned one row: 4416, 640, 900.

8. Replay this write. `block: this write token was already used`

   `POST /api/record/replay` presents the same exchanged token. The card is `The replayed write was refused`, `not recorded`, authorization `this write token was already used`. The invoice count for 4416 stayed 1.

Deny is the same opening through step 4. On this run the sentence was `Record invoice 4418 for Northwind, 210 dollars, purchase order 900.` The pending line was `record_invoice pending approval lDoWTn5o3LRgPuX6cMYn4eZk`. `POST /api/record/deny` then printed `block: The person denied this write. Nothing was written.` `SELECT id FROM invoices WHERE id = 4418` returned zero rows. A changed field, a different token id, an unknown approval, or an approval older than 120 seconds is refused before Vault is called. The unit tests that name those refusals are in [Syndic in five minutes](./SECURITY_OVERVIEW.md#the-new-checks).

## Record a product

The files and the sentences are in [Adding a model](./NEW_MODEL.md#product-step-by-step). The person is `alice · accounts payable`. The Record menu is Product. The products table is empty after bootstrap. The fixture named pallet in `rules/ap.product.yaml` is a sample the rule check uses. Bootstrap does not insert it. The first sentence, `Record a product named pallet.`, stores product 1 when the table is empty. The sentence in this section, `record a product named iPhone`, is a later row. The body is `POST /api/record` with `record` `product`. The model returns `{"name":"iPhone","product_id":null}`. The screen calls `record_product`. The gateway assigns the next id. On the run below that next id was 3, because two products were already stored.

1. The web process asks Ollama for the JSON object. This call is not a gateway line. A sentence that names no product stops here. The card is "Nothing was written", "not recorded", and "Not contacted. The ledger was not opened."

2. `exchanged sub=alice role=accounts-payable act=spiffe://syndic.example/workload/ap-agent aud=syndic`

   The same exchange as an ask. OpenFGA allows Alice and the AP agent on `tool:console`.

3. `POST /mcp` 200, with no gateway sentence of its own

   This is `initialize`.

4. `record_product pending approval …`

   OpenFGA allows `tool:record_product`. The gateway returns the coerced fields and an approval id. Vault is not called yet.

5. Approve. `record_product 3 recorded=True role revoked`

   After Approve, Vault mints `ap-product-record`. The gateway takes advisory lock `100`, assigns the id when the JSON id is null, inserts `iPhone`, and revokes the role before the answer. The audit line is `decision` allow and `vault_login` true. `payable` is not set.

6. The body `POST /api/record/approve` returns

   Headline `Product 3 recorded`, `recorded` true, noun Product, tool `record_product`, name iPhone, workload `spiffe://syndic.example/workload/ap-agent`, ledger `Row written. Credential revoked before the result returned.`, and the note `The model filled in the fields. This screen called record_product.` The body has no password and no lease id.

## Look up a product

Ask, person `alice · accounts payable`, rule `ap.product`, question `Is there a product named iPhone?` The published rule in this tree is version 4. The condition is `name` present. The opening is the same exchange as an invoice ask: Alice and the AP agent, HTTP 200.

`search_policy passages=1 payroll_opened=false on behalf of alice role=accounts-payable`

The word `product` selects the clause from `ap.product`. The pay rule and the receipt rule are not consulted.

`match_product rows=1 payable=true rule=ap.product@4 role=accounts-payable vault=ap-product-match revoked`

OpenFGA allows `tool:match_product`. Vault mints `ap-product-match`, which can `SELECT` from `products`. The model turned the question into a filter on `name`. The query on the card is that filter wrapped around the connector's `SELECT`:

```text
SELECT * FROM ( SELECT id AS product_id, name AS name FROM products ) AS row
WHERE lower(row.name) LIKE '%iphone%' ORDER BY row.product_id LIMIT 20
```

The spelling in the pattern follows the question. `iPhone` and `iphone` are different stored names, and the comparison is on the lowercased text, so the pattern is lowercase. A stored name `pallet123` matches a question that contains `pallet`, because the pattern is `%pallet%`. The rule then runs on the row that came back. Version 4 sets `payable` true when the name is present. The headline is `Product 3 is in the catalog` for the iPhone row from the record above. The body has the name, `payable` true, the clause `A named product is in the catalog.`, and the ledger line `Row read. Credential revoked before the result returned.`

A name that was never recorded has no `match_product` row. The headline is `No product matched`. `payable` is not set. The ledger is not read.

A question asked while a newer draft is only "in review" still prints `rule=ap.product@4`, or whichever version is in `rules/ap.product.yaml`. The card can say `Product 1 is in the catalog` for a name that a submitted `in` condition would refuse. Publish is the step that changes the version on this line. After an `in` list of `tank1` is published, the same `LIKE` line can still return `pallet123`, and the rule line is `payable=false` with the reason `product is not tank1`. Taking that condition off, and publishing again, returns the line to `payable=true` for any present name.

Choosing Bob before Ask, on `ap.product` as on `ap.pay`, stops at the exchange. The headline is `No tool token`. The sequence names `bob · engineering`. There is no `match_product` line, and the products table is not opened.

## After the calls

A payable match leaves no role behind. After the 4411 curl:

```bash
docker compose exec -T postgres psql -U payables -d payables -c \
  "SELECT count(*) FROM pg_roles WHERE rolname = '$(tr -d '\n' < .state/last_role.txt)'"
```

The count is `0`. The name in `.state/last_role.txt` is the operator's note. The JSON the screen returned does not contain it.
