# What a run prints

Adding a vehicle, a warehouse, and a contract is [Demo entities](./NEW_MODEL.md#demo-entities). `./scripts/demo/add_all.sh` runs that. [Vehicle, step by step](./NEW_MODEL.md#vehicle-step-by-step) is the vehicle by hand. This page is what a question prints after that row exists.

This is one pass against the running stack. The questions name a vendor, a description, or a quantity. They do not name the invoice id. The model writes the filter, the gateway runs the connector's `SELECT`, and the headline comes from the rule. Staff compensation stays on `ap.pay`. Bob is refused before a filter is named. The gateway lines are `docker compose logs gateway`. The JSON is the body of `POST /api/ask`. That body includes `rule`. A missing rule is HTTP 400 and never reaches the gateway. `gateway/web.py` sends the MCP calls. The headline is the rule's template filled from `payable`.

The page starts after the stack is up. The image build, the SPIRE join, Vault, OpenFGA, and Postgres are `./scripts/bootstrap.sh`, and that script's steps are in [Demo](./DEMO.md). Ollama is already the Mac app, with `qwen2.5:7b` loaded. Those steps print nothing in the lines below. The rule version in these lines is the published version. A later publish that passes its fixtures reloads the gateway, and the next match prints that new version. A publish that fails leaves these lines as they are. A draft that is only submitted leaves them as they are too. Ask reads `rules/<id>.yaml`, and Submit for review writes `policy/drafts/rules/<id>.json`.

The person menu chooses who is at the screen before any of these calls. Choosing Alice sets User to alice and Role to accounts payable. Choosing Bob sets User to bob and Role to engineering. The lines below for a payable invoice are Alice's. Bob's refusal is its own section. Record posts as Alice.

The screen process does not print a SPIFFE line of its own. SPIRE names it because the compose service runs as uid 1001. The gateway log is where the actor shows up.

## Pay invoice 4411

The command is the curl in [Demo](./DEMO.md), or the first button with `ap.pay` selected. The question is "Can we pay Northwind's packing-supplies invoice for 9800?" The body also sends `"rule":"ap.pay"`. The model returns a `where` list. The gateway runs the invoice `SELECT` with that filter.

1. `exchanged sub=alice role=accounts-payable act=spiffe://syndic.example/workload/ap-agent aud=syndic`

   The web process fetches a JWT-SVID with audience `pay-gateway`. SPIRE's Unix attestor selects uid 1001 and returns the AP agent. The process mints Alice's assertion locally, signed with the identity-provider key: subject alice, group accounts-payable, audience `pay-gateway`. It posts both tokens to `POST /oauth/token` and asks for audience `syndic`. The gateway checks that the assertion has a group, that the actor is present, and that the requested audience is `syndic`. It does not keep a list of allowed SPIFFE IDs. OpenFGA then allows `user:alice` as asker and `agent:ap-agent` as executor on `tool:console`. The gateway mints a new token signed with the on-behalf-of key. The subject is still Alice. The actor is the AP agent. The audience is now `syndic`. The lifetime is two minutes. The access log for this line is `POST /oauth/token` 200.

2. `POST /mcp` 200, with no gateway sentence of its own

   This is `initialize`. It does not check either token. The server name in the result is `syndic`.

3. `search_policy passages=1 payroll_opened=false on behalf of alice role=accounts-payable`

   The agent sends `tools/call` with Alice's exchanged token in `Authorization` and a fresh SPIFFE JWT in `X-Workload-SVID`. The arguments are the question and `rule` `ap.pay`, so only that rule's word lists are consulted. OpenFGA allows the tool and allows `corpus:ap`. The payroll check is denied, so `corpus/payroll/staff-pay.md` is not opened.    The question contains `pay` and `invoice`, so the tool returns the clause from `ap.pay` version 2. Vault is not called. The audit line has `decision` allow, `vault_login` false, `row_count` 1. The screen then asks the model for the filter. That call is not a gateway line.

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

The same question with `"via_planner": true` exchanges twice. The planner, uid 1004, exchanges Alice's token. The AP agent exchanges that hop-1 token. The gateway log names the nested chain. The asked line is `Asked by alice through the planner agent, then the AP agent`. The match line is the same `match_invoice` as above.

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

The person is `alice · accounts payable`. The Record menu is Invoice. The sentence is `Record invoice 4416 for Northwind, 640 dollars, purchase order 900.` The model returns the write columns. The first `POST /api/record` returns `pending` true and an `approval_id`. Vault is not called. Approve posts `/api/record/approve` with that id. The gateway then mints `ap-invoice-record`, inserts the row, and revokes the role. Replay this write posts `/api/record/replay` and is refused: `this write token was already used`. Deny posts `/api/record/deny` and writes nothing.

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
