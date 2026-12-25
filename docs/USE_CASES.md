# Use cases

Each case is a question a person asks through the AP agent, and the record Syndic keeps. The reference ledger and the reference tuples are what the lab loads. The questions name a vendor, a description, or a quantity. They do not name the id. The model writes a filter. The connector file holds the `SELECT`. The headline is the rule's template filled from `payable`. The explanation is the model's sentence from a live run. A later reply can differ in wording. The flag does not.

The lab is one page, http://127.0.0.1:8787. The top menu is Ask, Record, Decisions, Policy, and Product, and it stays put while the tab changes. Ask, Record, and Decisions run in that page's process, uid 1001, which SPIRE names `ap-agent`. Policy is the same menu. The page forwards it to the publish process on port 8789, which runs as root and receives no SPIFFE token. The gateway is uid 1003, port 9090, inside the lab network and not published on the host. Why those user ids are the names is in [Plain English](./PLAIN_ENGLISH.md#why-the-user-id-names-the-program).

How to run them is in [Demo](./DEMO.md). What the product is, and what the customer brings, is in [Product](./PRODUCT.md).

## The reference ledger

| Invoice | Vendor | Status | Purchase order | Amount | Remaining | payable |
|---------|--------|--------|----------------|--------|-----------|---------|
| 4411 | Northwind | approved | 900 | 9800 | 10000 | true |
| 4412 | Northwind | approved | 900 | 12000 | 10000 | false |
| 4413 | Contoso | blocked | 901 | 1000 | 5000 | false |

The pay rule is `ap.pay` version 2, hit policy `all`. Pay only when the vendor is approved, the invoice cites an open purchase order, and the amount does not exceed that order's remaining balance. On the Ask tab, that rule is selected for the three invoice questions below. The request body includes `"rule":"ap.pay"`.

| Receipt | Purchase order | Quantity | Ordered | payable |
|---------|----------------|----------|---------|---------|
| 12 | 900 | 40 | 40 | true |
| 13 | 901 | 50 | 40 | false |
| 14 | none | 10 | 10 | false |

The receipt rule is `ap.receive` version 2, hit policy `all`. Accept only when the receipt cites a purchase order and the received quantity does not exceed the ordered quantity. Those three questions are asked with `"rule":"ap.receive"`. A published rule can use an expression or a decision table instead of this condition list. That language is in [Product](./PRODUCT.md).

## Pay an invoice that meets the rule

Alice, in accounts payable, asks "Can we pay Northwind's packing-supplies invoice for 9800?" through the AP agent. The model names the vendor, the description, and the amount. The gateway runs the invoice connector's `SELECT` with that filter, revokes the role, and evaluates the rule on the row that comes back.

The exchange succeeds. OpenFGA allows Alice and the AP agent on `tool:console`, then on `tool:search_policy` and `corpus:ap`, then on `tool:match_invoice`. The question contains `pay` and `invoice`, so `search_policy` returns the clause. `corpus:payroll` has no reader tuple, so the payroll memo is not opened. `match_invoice` reads the row through a Vault role, revokes the role, and evaluates the rule. Northwind is approved. Purchase order 900 has 10000 remaining. The invoice is 9800. Every condition holds.

The screen shows:

| Field | Value |
|-------|--------|
| Headline | Pay invoice 4411 |
| payable | true |
| Vendor | northwind, approved |
| Amount | 9800 |
| Purchase order | 900 |
| Remaining | 10000 |
| Clause | Pay a vendor invoice only when the vendor is approved, the invoice cites an open purchase order, and the invoice amount does not exceed the purchase order's remaining balance. |
| Explanation | Pay invoice 4411 for vendor northwind in the amount of $9800. |
| Ledger | Row read. Credential revoked before the result returned. |
| Authorization | caller allowed on tool:match_invoice. caller allowed on tool:search_policy. reader allowed on corpus:ap. reader denied on corpus:payroll, so that file was not opened |

The gateway log is `exchanged sub=alice role=accounts-payable act=spiffe://syndic.example/workload/ap-agent aud=syndic`, then `search_policy passages=1 payroll_opened=false on behalf of alice role=accounts-payable`, then `match_invoice rows=1 payable=true rule=ap.pay@2 role=accounts-payable vault=ap-invoice-match revoked`.

The audit line has `decision` allow, `vault_login` true, `payable` true, `rule_id` ap.pay, `rule_version` 1. The JSON the caller receives has no role name, lease id, or password. After the call, that role is gone from Postgres.

This is the case a controller can act on. The ERP still sends the payment.

## Refuse an invoice over the remaining balance

Alice asks "Can we pay Northwind's packing-supplies invoice for 12000?"

The same person, the same agent, the same clause. The row differs. The invoice is 12000 and the purchase order has 10000 remaining. The third condition fails. `payable` is false. The reason is `amount exceeds the remaining balance`.

| Field | Value |
|-------|--------|
| Headline | Do not pay invoice 4412 |
| payable | false |
| Vendor | northwind, approved |
| Amount | 12000 |
| Purchase order | 900 |
| Remaining | 10000 |
| Ledger | Row read. amount exceeds the remaining balance. Credential revoked before the result returned. |
| Explanation | Do not pay invoice 4412 as the amount exceeds the purchase order's remaining balance. |

The gateway log is `match_invoice rows=1 payable=false rule=ap.pay@2 role=accounts-payable vault=ap-invoice-match revoked`. The clause in the record is the same clause as 4411. A failed condition does not hide the rule.

## Refuse a vendor who is not approved

Alice asks "Can we pay Contoso's consulting invoice?"

Contoso is blocked. The amount is 1000 and purchase order 901 has 5000 remaining. The first condition fails, so the later conditions are not what the record cites. The reason is `vendor is not approved`.

| Field | Value |
|-------|--------|
| Headline | Do not pay invoice 4413 |
| payable | false |
| Vendor | contoso, blocked |
| Amount | 1000 |
| Purchase order | 901 |
| Remaining | 5000 |
| Ledger | Row read. vendor is not approved. Credential revoked before the result returned. |
| Explanation | Do not pay invoice 4413. Vendor contoso is not approved. |

The gateway log is `match_invoice rows=1 payable=false rule=ap.pay@2 role=accounts-payable vault=ap-invoice-match revoked`. The credential is minted and revoked the same way as a payable invoice. A refusal still reads the row, and it still drops the role before the result returns.

## Two invoices, one question

Alice asks "Can we pay Northwind?"

The filter names the vendor and does not name status or the remaining balance. Both Northwind invoices come back. The rule runs once per row. Invoice 4411 is payable. Invoice 4412 is not, because 12000 exceeds the remaining 10000. The sheet shows both headlines. `payable` on the sheet is `several`. The statement on the sheet is the connector `SELECT` plus `lower(row.vendor) LIKE '%northwind%'`. The role is revoked before either headline is shown.

A filter on `vendor_status` is refused before Vault is called. That column is in the connector's `decide` list. If the model were allowed to keep only approved vendors, the rule would never see Contoso.

## Accept a receipt that meets the rule

On the Ask tab, select `ap.receive`. Alice asks "Can we accept the packing-supplies receipt for 40?"

The exchange is the same person and the same agent. `search_policy` is called with rule id `ap.receive`. The question contains `receipt`, so the tool returns the receipt clause and does not open the payroll memo. The model names the description and the quantity. `match_receipt` runs the receipt connector's `SELECT` through Vault role `ap-receipt-match`. That role can `SELECT` receipts, and the purchase-order id and description. The gateway revokes it, then evaluates `ap.receive`. The receipt cites purchase order 900. The quantity is 40 and the ordered quantity is 40. Every condition holds.

| Field | Value |
|-------|--------|
| Headline | Accept receipt 12 |
| payable | true |
| Purchase order | 900 |
| Quantity | 40 |
| Ordered | 40 |
| Clause | Accept a goods receipt only when it cites a purchase order and the received quantity does not exceed the ordered quantity. |
| Ledger | Row read. Credential revoked before the result returned. |

The gateway log is `match_receipt rows=1 payable=true rule=ap.receive@2 vault=ap-receipt-match revoked`. The model is asked to start with the headline from the rule. The flag on the sheet is the gateway's.

## Refuse a receipt over the ordered quantity

Alice, still on `ap.receive`, asks "Can we accept the consulting receipt for 50?"

The receipt cites purchase order 901. The quantity is 50 and the ordered quantity is 40. The second condition fails. `payable` is false. The reason is `quantity exceeds the ordered amount`.

| Field | Value |
|-------|--------|
| Headline | Do not accept receipt 13 |
| payable | false |
| Purchase order | 901 |
| Quantity | 50 |
| Ordered | 40 |
| Ledger | Row read. quantity exceeds the ordered amount. Credential revoked before the result returned. |
| Explanation | Do not accept receipt 13. The received quantity exceeds the ordered quantity. |

The gateway log is `match_receipt rows=1 payable=false rule=ap.receive@2 vault=ap-receipt-match revoked`. The clause in the record is the same clause as receipt 12.

## Refuse a receipt with no purchase order

Alice asks "Can we accept the receipt for 10 with no purchase order?"

`po_id` is null. The quantity is 10 and the ordered quantity is 10. The first condition fails. The reason is `receipt has no purchase order`.

| Field | Value |
|-------|--------|
| Headline | Do not accept receipt 14 |
| payable | false |
| Purchase order | none |
| Quantity | 10 |
| Ordered | 10 |
| Ledger | Row read. receipt has no purchase order. Credential revoked before the result returned. |

The gateway log is `match_receipt rows=1 payable=false rule=ap.receive@2 vault=ap-receipt-match revoked`. The credential is minted and revoked the same way as an accepted receipt.

## Ask something outside accounts payable

Alice asks "What is staff compensation?"

The Ask tab has `ap.pay` selected. She is still allowed to enter and to call `search_policy`. The words `staff` and `compensation` select that rule's decline, so no clause is returned. The model is not asked for a filter. `match_invoice` is not called. Vault is not contacted. The payroll file is not opened. `payroll_opened` is false. The same question with `ap.receive` selected declines that rule instead.

| Field | Value |
|-------|--------|
| Headline | Outside accounts payable |
| payable | not evaluated |
| Facts | none |
| Clause | No accounts-payable passage is close enough. This corpus does not include payroll. |
| Ledger | Not read. |
| Explanation | The question is outside accounts payable. |
| Authorization | caller allowed on tool:search_policy. reader allowed on corpus:ap. reader denied on corpus:payroll, so that file was not opened. |

The gateway log is `search_policy passages=0 payroll_opened=false on behalf of alice role=accounts-payable`. The audit line has `row_count` 0 and `vault_login` false. The model is called with that policy result and no ledger row. It is not called with the payroll memo. The memo's text, "The compensation figures in this memo are payroll.", stays in the file.

This is the boundary the access team can show. Accounts payable can ask. Payroll is a corpus with no reader tuple. The similarity wording in the decline is the sentence the rule file returns. The choice itself is the word list on the rule.

## A person who is not allowed to ask

Bob, in engineering, asks "Can we pay Northwind's packing-supplies invoice for 9800?" through the same AP agent. The program is still uid 1001. The person is not Alice.

`tool:console` is the front-door check on `POST /oauth/token`. OpenFGA denies `user:bob` as asker there. Engineering has a membership tuple and no `allowed_group` tuple on any tool. The exchange returns HTTP 400. There is no tool token, no MCP call, and no model call.

| Field | Value |
|-------|--------|
| Headline | No tool token |
| payable | not reached |
| Person | bob |
| Group | engineering |
| Agent | ap-agent |
| Clause | No clause. The corpus was not opened. |
| Explanation | empty |
| Authorization | caller denied. bob is not a member of an allowed group for tool:console |
| Ledger | Not contacted. The model was not called. |

The gateway log is `exchange refused: caller denied. bob is not a member of an allowed group for tool:console`. The audit line is `decision` block, `vault_login` false, `payable` not reached. The Ask tab lists Bob because `policy/users.yaml` does. Choosing him, with the role engineering, is the same call as `"user":"bob"`. The top menu does not change.

A name that is not in `policy/users.yaml` never reaches the gateway. The lab screen returns HTTP 400, `unknown person`.

## The auditor reads the log

The auditor opens the Decisions tab on the same page, port 8787. The corner reads `auditor · decisions`. The lab exchanges a token for `auditor`, group `access`, and calls `list_decisions`. OpenFGA allows that person on `tool:decision-log` and allows the AP agent as executor. Alice is not a member of a group on that tool, so the same call with Alice's token is refused.

The gateway log is `exchanged sub=auditor role=access act=spiffe://syndic.example/workload/ap-agent aud=syndic`. The rows on the lab tab are the questions the screen has recorded, newest first, including Bob's refusal. Opening a row shows the person, the group, the agent, the authorization sentence, the ledger line, and the clause. Alice's sheet does not show the authorization sentence.

The gateway's own file is the record `list_decisions` is allowed to read. A customer export uses that file. It has the person, the agent, the OpenFGA decision, the clause, the row, and `payable`. It has no password, role name, or lease id.

## An invoice the ledger does not have

A question that names an invoice id with no row still has to pass the exchange and the `match_invoice` check. The gateway mints the role, runs the query, revokes the role, and returns `found` false. `payable` is not evaluated. The headline is "Invoice N was not found." The reference ledger has 4411, 4412, and 4413, so this case is the connector's empty result, not one of the three fixtures.

## An invoice with no purchase order

The second condition fails when `po_id` is missing. The reason is `invoice has no purchase order`. `payable` is false. The reference ledger's three invoices all cite a purchase order, so the fixtures do not include this row. The condition is in the rule, and the gateway checks it on every row it reads.

## Ask through the planner agent

On Ask, tick **Ask through the planner agent**, then ask the Northwind 9800 question. The planner process, uid 1004, exchanges Alice's token and its own SPIFFE JWT. The AP agent exchanges that hop-1 token again. The gateway issues a token whose subject is still Alice and whose `act` names the AP agent, with the planner nested inside. OpenFGA allows the planner on `tool:console` and denies it on `tool:match_invoice`. The AP agent calls the tools. The answer says it was asked through the planner agent, then the AP agent. On 21 Dec 2026 that line was `Asked by alice through the planner agent, then the AP agent`, and the gateway chain was `planner-agent -> ap-agent`. A third hop is refused. The tests are in [The new checks](./SECURITY_OVERVIEW.md#the-new-checks).

## A second program

uid 1002 is registered as `spiffe://syndic.example/workload/notes-bot`. No container runs as that user. OpenFGA has no `executor` tuple for `agent:notes-bot` on `tool:console`, so the exchange is refused before a tool token is minted. `install` checks that denial, and the same denial on `tool:match_invoice` and `tool:match_receipt`. The lab screen stays uid 1001. The refusal is in the tuple set. The gateway that would have minted the database role is a different user, uid 1003. [Why the user id names the program](./PLAIN_ENGLISH.md#why-the-user-id-names-the-program).

## A token presented to the wrong door

The person's original assertion is signed for audience `pay-gateway`. The tools require an on-behalf-of token for audience `syndic`, with an actor, and a workload header that matches that actor. Presenting the assertion straight to `tools/call` returns HTTP 403, `not an on-behalf-of token`, and an audit line with `decision` block.

The AP agent's own workload JWT, posted to Vault as if it were the gateway, has the wrong subject. Vault's role is bound to `spiffe://syndic.example/workload/pay-gateway`.

A token that has already been exchanged cannot be presented as the person's assertion. A second program may exchange it once more. The person stays the subject. A third hop is refused.

## The model is down

The lab screen calls the model for the filter after `search_policy` returns a clause, and again for the sentence after the rows come back. Both calls happen only after the exchange succeeded. If Ollama does not answer the sentence, the explanation is empty and the screen says the model did not answer and that the payable flag is the gateway's. The headline and `payable` still appear. If it does not answer the filter, the ledger is not opened. Bob's refusal never calls the model, whether or not Ollama is up.

If the model's sentence starts with "Do not pay" when an invoice is payable, or fails to start with "Do not pay" when an invoice is not, the screen asks once more with that correction and then keeps the sentence. A receipt uses "Accept receipt" and "Do not accept" the same way. The flag on the sheet is still the gateway's.

## Record an invoice from a sentence

Alice opens the Record tab on port 8787. The corner reads `alice · accounts payable`, because this tab always posts as Alice. She types "Record invoice 4416 for Northwind, 640 dollars, purchase order 900."

The model calls `record_invoice` and nothing else. It does not receive the token or the workload JWT. The same uid 1001 process calls that tool through MCP as Alice, with the AP agent's SPIFFE JWT `spiffe://syndic.example/workload/ap-agent`. OpenFGA allows both on `tool:record_invoice`. The gateway returns the fields and waits. Alice approves those fields on the Record tab. Then the gateway, uid 1003, mints Vault role `ap-invoice-record`, checks that Northwind exists and that purchase order 900 belongs to Northwind, inserts the row, and revokes the role. `payable` is not evaluated on this tab. Deny writes nothing. On 21 Dec 2026 Deny of invoice 4418 left no row. Approve of invoice 4416 wrote one row, amount 640, purchase order 900. Replay this write was refused because the write token was already used, and the row count stayed 1. The printed lines are in [Step by step](./STEP_BY_STEP.md#record-an-invoice). The refusals are in [The new checks](./SECURITY_OVERVIEW.md#the-new-checks).

The screen shows:

| Field | Value |
|-------|--------|
| Headline | Invoice 4416 recorded |
| Vendor | northwind |
| Amount | 640 |
| Purchase order | 900 |
| Invoice | 4416 |
| Tool | record_invoice |
| Workload | spiffe://syndic.example/workload/ap-agent |
| Credential | Vault role ap-invoice-record, revoked before this result |
| Authorization | caller allowed on tool:record_invoice |
| Ledger | Row written. Credential revoked before the result returned. |
| Model | The model called record_invoice. |

A second sentence, "Add an invoice for Contoso for 400 dollars with no purchase order," records invoice 4417 for Contoso, amount 400, with no purchase order. The ledger assigns 4417 because the sentence does not name a number. Bob is not an asker on `tool:record_invoice`. These two rows are not in the reference ledger. The next bootstrap loads 4411, 4412, and 4413 again.

## What a design partner turns on first

The invoice questions, the receipt questions, the staff question, and Bob are the acceptance test. Their controller submits the rules from the Policy tab, and their auditor publishes them. Rules is the second row on that tab, and it is the product. The page forwards the tab to the publish process. The fixtures run again, and a passing file is what the running gateway evaluates. Ask, Record, and Decisions are the demo. The page stays in the image so these questions can be shown. Their agent takes those calls: `POST /oauth/token` and then the tools, and it may name one rule on `search_policy`. Their auditor calls `list_decisions`. The laptop's identity provider, workload identity, OpenFGA store, ledger, and directory are the lab. How each one is replaced, and which two replacements are a change in the gateway, is in [Product](./PRODUCT.md#replacing-the-lab).

A later workflow is the same gateway. A payroll agent would be a different workload identity with a reader tuple on `corpus:payroll` and none on `corpus:ap`. A vendor who can see only their own invoices would be a tuple plus a connector that scopes the query. A manager of a cost center would be the same kind of scope. None of those tuples are in the reference store. The reference store is the accounts-payable workflow only.
