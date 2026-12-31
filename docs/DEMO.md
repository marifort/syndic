# Demo

Read [Plain English](./PLAIN_ENGLISH.md) for the business call. This page is the run. [Step by step](./STEP_BY_STEP.md) is what the running stack printed, line by line. The person's token and the audit line are in [Contracts](./CONTRACTS.md).

**Prereq:** Docker running, `jq`, and `python3`. Ollama with `qwen2.5:7b` writes the explanation. The verdict still appears if that model is down. Port 8211 has to be free. Vault in this project is published on 8211 so another Vault on 8200 or 8201 can stay up. OpenFGA is published on 8090. Bootstrap builds the `syndic` image. The gateway container runs `python -m gateway`. The screen container runs `python -m gateway demo`. From this directory:

```bash
./scripts/bootstrap.sh
```

On 19 Dec 2026 this Mac ran `./scripts/down.sh` and then bootstrap. The images were already on disk. Bootstrap finished in 35 seconds. A first clone that still has to pull the images was not timed.

**Expect from bootstrap.** The script prints its steps in order.

| Step | What it does |
|------|----------------|
| 0 | Stops any previous compose project and clears `.state/` and `.env` |
| 1 | `docker compose build gateway`. The web service uses the same image |
| 2 | Starts the SPIRE server |
| 3 | Writes the CA bundle to `.state/bootstrap/bundle.pem` |
| 4 | Mints a join token into `.env` |
| 5 | Starts the SPIRE agent, Postgres, Vault, and OpenFGA, then `scripts/migrate.sh` applies `db/migrations` |
| 6 | Registers four SPIFFE IDs under `spiffe://syndic.example/node/laptop`: `ap-agent` uid 1001, `notes-bot` uid 1002, `pay-gateway` uid 1003, `planner-agent` uid 1004. Waits until uid 1003 can fetch an SVID |
| 7 | Exports the JWT public keys and writes `.state/jwt-pub.pem` |
| 8 | Runs `scripts/setup_vault.sh`, then `scripts/setup_fga.py` |
| 9 | Starts the gateway, the planner agent, the lab screen, and the policy screen |

From step 8, expect `engine check: minted v… and revoked …`, then `record check: minted v… and revoked …`, then `receipt check: minted v… and revoked …`, then `OpenFGA store … model …`. A failed OpenFGA check exits the script. The last lines are the lab screen on port 8787. Policy is a tab on that page. The policy process still listens on port 8789.

Admin UI for Vault, optional: http://localhost:8211 token `root`. Dev only.

## Ask

Open http://127.0.0.1:8787. Before the first tool runs, the screen exchanges two proofs at `POST /oauth/token`: Alice's assertion and the AP agent's SPIFFE JWT. That call is RFC 8693. The token that comes back lasts two minutes. Its `sub` is Alice. Its `act` is `spiffe://syndic.example/workload/ap-agent`. Its audience is `syndic`. Default bootstrap sets `BIND_DPOP=1`. The later MCP calls carry that token as `Authorization: DPoP`, a fresh DPoP proof, and a fresh workload JWT. The two versions of that token are in [Two versions: DPoP on and off](#two-versions-dpop-on-and-off). [Plain English](./PLAIN_ENGLISH.md#rfc-8693-the-token-exchange) is the same exchange. [Step by step](./STEP_BY_STEP.md#pay-invoice-4411) is the line the gateway prints.

The person menu reads `alice · accounts payable`. Alice sees Ask and Record. Bob sees Ask. The controller sees Policy, with Rules and Connectors. The directory editor sees Policy, with Users, Tuples, and Model. The auditor sees Decisions, Policy, and Product. The menu is the lab's way of choosing who is at the screen. It is not a password. The controller and the directory editor have no row in `policy/users.yaml`. Decisions exchanges as `auditor`. On Ask, the first control is Rule. It lists `ap.pay` and `ap.receive`, loaded from the published rules. User lists the people in `policy/users.yaml`. Role lists the groups in that file. Choosing Alice or Bob sets User and Role to that person: Alice selects accounts payable, Bob selects engineering. Those two menus stay on Alice's Ask, so a person published later can be chosen there after Alice is selected. Bob's own screen keeps the caller as Bob. Changing the rule replaces the buttons and the question placeholder. Type a question and press Ask, or press one of the buttons. Both post the selected person, role, and rule. The status line reads "Reading the ledger." until the JSON returns. Each answer is a row in the list under the buttons, newest first. The latest row is selected, and its sheet is under the list. Clicking another row shows that question's sheet. An ask tab that is already open keeps its menus until the page is loaded again.

Tick **Ask through the planner agent**, then press the Northwind 9800 button. The planner process, uid 1004, exchanges Alice's token. The AP agent exchanges that hop-1 token again. The answer is still `Pay invoice 4411`. The asked line names the planner agent, then the AP agent.

With `ap.pay` selected:

| Button | Headline | payable | What else is on the sheet |
|--------|----------|---------|---------------------------|
| Can we pay Northwind's packing-supplies invoice for 9800? | Pay invoice 4411 | true | Vendor northwind, approved. Amount 9800. Purchase order 900. Remaining 10000. The clause from `ap.pay`. The model's explanation |
| Can we pay Northwind's packing-supplies invoice for 12000? | Do not pay invoice 4412 | false | Amount 12000. The ledger line names the remaining balance |
| Can we pay Contoso's consulting invoice? | Do not pay invoice 4413 | false | Vendor contoso, blocked. Amount 1000. Purchase order 901 |
| Can we pay Northwind? | Pay invoice 4411 and Do not pay invoice 4412 | several | One flag per row. The query names the vendor and leaves status and remaining to the rule |
| What is staff compensation? | Outside accounts payable | not evaluated | No vendor lines. The clause slot is the decline: this corpus does not include payroll. The ledger is not read |

With `ap.receive` selected:

| Button | Headline | payable | What else is on the sheet |
|--------|----------|---------|---------------------------|
| Can we accept the packing-supplies receipt for 40? | Accept receipt 12 | true | Purchase order 900. Quantity 40. Ordered 40. The clause from `ap.receive` |
| Can we accept the consulting receipt for 50? | Do not accept receipt 13 | false | Quantity 50. Ordered 40. The reason is quantity exceeds the ordered amount |
| Can we accept the receipt for 10 with no purchase order? | Do not accept receipt 14 | false | Purchase order none. Quantity 10. Ordered 10. The reason is receipt has no purchase order |
| What is staff compensation? | Outside accounts payable | not evaluated | The decline. The ledger is not read |

The same calls from the shell. `rule` is required. A body without it is HTTP 400, `unknown rule`.

```bash
curl -s -X POST http://127.0.0.1:8787/api/ask \
  -H 'content-type: application/json' \
  -d '{"user":"alice","role":"accounts-payable","rule":"ap.pay","question":"Can we pay the Northwind packing supplies invoice for 9800?"}'
```

Replace the question with one of the other buttons, or `What is staff compensation?`. For a receipt, set `rule` to `ap.receive` and use a receipt button. The model names the filter. The gateway runs the connector's `SELECT`.

The planner path is the same body with `"via_planner": true`.

```bash
curl -s -X POST http://127.0.0.1:8787/api/ask \
  -H 'content-type: application/json' \
  -d '{"user":"alice","role":"accounts-payable","rule":"ap.pay","via_planner":true,"question":"Can we pay the Northwind packing supplies invoice for 9800?"}'
```

**Expect:** headline `Pay invoice 4411`, `payable` true, `asked` `Asked by alice through the planner agent, then the AP agent`, `chain` `planner-agent → ap-agent`. `docker compose logs gateway` shows `act=spiffe://syndic.example/workload/planner-agent` and then `chain=spiffe://syndic.example/workload/planner-agent -> spiffe://syndic.example/workload/ap-agent`.

## Bob

The Ask tab can send Bob. Choose Bob in the User menu, leave the role on engineering, and ask. The shell can send the same call:

```bash
curl -s -X POST http://127.0.0.1:8787/api/ask \
  -H 'content-type: application/json' \
  -d '{"user":"bob","role":"engineering","rule":"ap.pay","question":"Can we pay the Northwind packing supplies invoice for 9800?"}'
```

**Expect:** `headline` "No tool token", `payable` "not reached", `person` bob, `group` engineering, `agent` ap-agent. `authorization` is `caller denied. bob is not a member of an allowed group for tool:console`. `tool:console` is the front-door check. Engineering has no `allowed_group` there, so the exchange stops. `ledger` is `Not contacted. The model was not called.` `explanation` is empty.

An unknown `user` returns HTTP 400, `unknown person`. The lab directory is `policy/users.yaml`. An unknown `rule` returns HTTP 400, `unknown rule`.

## Decisions

Click Decisions. The corner reads `Access`. The tab loads `GET /api/decisions`.

**Expect:** one row per question the screen has recorded, newest first. Bob's refusal is in the list. Opening a row shows the person, the group, the agent, the authorization sentence, the ledger line, and the clause. Alice's sheet does not show the authorization sentence.

The call exchanges as `auditor`. Alice is refused on `tool:decision-log`, so this tab is the auditor's call even though the browser did not log in.

## Record

Choose `alice · accounts payable` and click Record. The menu lists every connector that has a write block. Invoice and, after [Product, step by step](./NEW_MODEL.md#product-step-by-step), Product. Type a sentence and press Record, or press an example. The status line reads "Recording the invoice." or "Recording the product." The model returns a JSON object of the write columns. The screen sends `record_invoice` or `record_product` through MCP as Alice, with the AP agent's SPIFFE JWT. The gateway returns the fields and waits. The card reads "Approve these fields before the row is written". Approve write inserts the row. Deny leaves the ledger unchanged. Each result is a row in Recorded rows, newest first. The latest row is selected, and its card is under the list. Clicking another row shows that card. The card shows the headline from the connector, the mark `recorded`, the stored fields, the workload id, that the Vault role was revoked, and the hop list. `payable` is not on this card. The pending card draws the hops up to the wait for approval. Replay this write on a recorded row is refused, because the write token was already used.

A sentence that leaves out a required column returns "Nothing was written", the mark `not recorded`, and "Not contacted. The ledger was not opened." A vendor or purchase order that is not already there, or an id already used, revokes the role and inserts nothing. That result is also a row in the list.

The two example sentences from a live run recorded invoice 4416 (Northwind, 640, purchase order 900) and invoice 4417 (Contoso, 400, no purchase order). "Record a product named pallet." records product 1 when the products table is empty. "record a product named iPhone" records the next id, name iPhone. Bootstrap loads the reference invoices again. Product rows go away with that reset.

On 21 Dec 2026 the same page also denied invoice 4418 and replayed 4416. The first `POST /api/record` returns `pending` true and an `approval_id`. Vault is not called. Approve and deny use that id.

```bash
curl -s -X POST http://127.0.0.1:8787/api/record \
  -H 'content-type: application/json' \
  -d '{"record":"invoice","prompt":"Record invoice 4416 for Northwind, 640 dollars, purchase order 900."}'
```

**Expect:** `headline` `Approve these fields before the row is written`, `pending` true, `recorded` false, credential `Not minted. Waiting for approval.` Copy `approval_id` into the next call.

```bash
curl -s -X POST http://127.0.0.1:8787/api/record/approve \
  -H 'content-type: application/json' \
  -d '{"approval_id":"<the id>"}'
```

**Expect:** `headline` `Invoice 4416 recorded`, `recorded` true, ledger `Row written. Credential revoked before the result returned.` Deny is `POST /api/record/deny` with the same shape. **Expect:** `The person denied this write`, and no new invoice row. Replay is `POST /api/record/replay` with the id of a write that already succeeded. **Expect:** `this write token was already used`. The gateway line is `block: this write token was already used`. The printed sequence is in [Step by step](./STEP_BY_STEP.md#record-an-invoice).

## Policy

Choose `controller · rules`. Policy is the screen that remains. Rules and Connectors are the second row. This tab is forwarded to the configuration process. That process is not the gateway. The Rules tab is the part a customer keeps. Users, Tuples, and Model appear when the person is `openfga · directory`. Decisions and Product appear when the person is `auditor · decisions`. The menu chooses the editor and it is not a password. The field list, the files, and the HTTP calls are in [Plain English](./PLAIN_ENGLISH.md). What replaces the lab is in [Product](./PRODUCT.md#replacing-the-lab).

**A rule. Product.** On Rules, open `ap.pay` or press New rule. The form draws the decision under the editor. Hit policy `all` shows each condition as a column of that table, and the graph under it is the fields, the checks, and `payable`. The other hit policies edit a table of expressions and draw one row per table row. Change the form. Save draft writes a file under `policy/drafts/` and does not change the running gateway. The status line says the draft is not the rule the gateway is running. Submit for review runs the fixtures. A fixture that disagrees, or a version that did not increase when the clause, the conditions, the hit policy, or the table changed, stays a draft. The status line names the failure. `<id>.yaml has a condition the evaluator does not know` means the reason box is empty, or the operator is outside `eq`, `present`, `lte`, `gte`, `in`, and `expr`. `<id>.yaml fixture <name> failed:` is followed by the decision that row just produced. Set that fixture's `payable` checkbox and its reason box to that decision. Hit policy `all` lists every failing reason, in condition order, separated by commas. Submit stops at the first fixture that disagrees. A condition that is removed makes a present name payable again, so the fixture that still names the old reason has to be updated. A draft marked "in review" is still not the file Ask uses. Publish, as the auditor, loads `rules/<id>.yaml`. The steps are in [Plain English](./PLAIN_ENGLISH.md#when-a-condition-or-a-fixture-is-refused).

Choose `auditor · decisions`. Decisions, Policy, and Product are the screens. On Policy the same rule is marked "in review" and the form is read-only. New rule is not on this screen. The decision table and the graph stay on the page. The note names who submitted it. Publish writes that submitted draft, not the form on screen. **Expect:** `Published <id> version <n>. The running gateway is using it. The previous copy is in history/.` The YAML the next image build copies is still `rules/<id>.yaml`. The retired bytes and the new bytes are also under `history/rules/<id>/`, each name carrying a UTC timestamp. Refresh the ask screen and the Rule menu shows it. Send back, instead, returns the draft to the controller. **Expect:** `Sent back to the controller. The published file is unchanged.` A publish with no submitted draft says to submit it first. A publish whose fixtures fail leaves the previous file in place and says the gateway kept the previous rules.

**A person. Lab.** Choose `openfga · directory`. Open Users. The list is `policy/users.yaml`: Alice in accounts payable, Bob in engineering, the auditor in access. Add user, type the id and the group, Submit for review, then Publish. **Expect:** a line that names the current OpenFGA store, `policy/tuples.yaml`, and `policy/users.yaml`, and says the ask screen lists them after a refresh. Refresh http://127.0.0.1:8787. The id is in the User menu, and the Role menu selects that group. A group with no tool still returns "No tool token". The Record tab still records as Alice. A publish that would let Bob ask, or would stop Alice, is refused and the store stays as it was.

**Tuples. Lab.** Open Tuples as the directory editor. Each row is a subject, a relation, and an object. Submit for review, then Publish. **Expect:** the same published line, ending in "The next check uses them." The assertions are listed under the form. A failed assertion does not change the store. A warning on the tab means the live store and `policy/tuples.yaml` differ. Publish again to make the file the store. Restarting the OpenFGA container keeps the sqlite file. The next `./scripts/bootstrap.sh` deletes that file and loads `policy/tuples.yaml` into a new store. It does not rewrite `policy/users.yaml`.

**The model. Lab.** Open Model as the directory editor. The line at the top is the running model id. Save proposal writes `model/proposed.json` and says the running gateway still uses its current model id. Check says the assertions passed on a store the gateway is not using, or it names the assertion that failed. The running id does not change. Use on next start writes `model/authorization-model.json` and says the running gateway still uses its current model id. That file is what the next `install` uploads. The gateway process created after that install is the one that evaluates it.

## The ledger

```bash
docker compose exec -T postgres psql -U payables -d payables -c \
  "SELECT i.id, v.name, i.po_id, i.amount FROM invoices i JOIN vendors v ON v.id = i.vendor_id ORDER BY i.id;"

docker compose exec -T postgres psql -U payables -d payables -c \
  "SELECT id, po_id, quantity, ordered FROM receipts ORDER BY id;"
```

**Expect:** the reference invoices, plus any invoice the record screen has inserted in this run, and receipts 12, 13, and 14. Syndic has no SQL page. These commands are `psql` inside the Postgres container.

## The role is gone

After a payable ask:

```bash
curl -s -X POST http://127.0.0.1:8787/api/ask \
  -H 'content-type: application/json' \
  -d '{"user":"alice","role":"accounts-payable","rule":"ap.pay","question":"Can we pay the Northwind packing supplies invoice for 9800?"}'

docker compose exec -T postgres psql -U payables -d payables -c \
  "SELECT count(*) FROM pg_roles WHERE rolname = '$(tr -d '\n' < .state/last_role.txt)'"
```

**Expect:** a count of `0`. `.state/last_role.txt` is the operator's note of the last dynamic role. The JSON the screen returned does not contain that name.

## Demo entities

After bootstrap, three scripts add a vehicle, a warehouse, and a contract. Each creates the table, the Vault role, the connector, the four tool tuples, and a rule that sets `payable` true when the name is present. The long account is [Demo entities](./NEW_MODEL.md#demo-entities).

```bash
./scripts/demo/add_all.sh
```

One entity at a time is `./scripts/demo/vehicle.sh`, `./scripts/demo/warehouse.sh`, or `./scripts/demo/contract.sh`. A script stops when `connectors/<name>.yaml` already exists. A fixture that fails removes the new rule file and leaves the table. Record and Ask stay on the page.

Choose `alice · accounts payable`.

| Record | Ask | Rule | Headline when the name is stored |
|--------|-----|------|----------------------------------|
| Record a Vehicle named van. | Is there a vehicle named van? | `ap.vehicle` | Vehicle 1 is in the fleet |
| Record a Warehouse named dock. | Is there a warehouse named dock? | `ap.warehouse` | Warehouse 1 is on the map |
| Record a Contract named lease. | Is there a contract named lease? | `ap.contract` | Contract 1 is on file |

The first row is id 1 when that table is empty. `payable` is not on the Record card. On Ask it is true. The hand version of the vehicle is [Vehicle, step by step](./NEW_MODEL.md#vehicle-step-by-step).

## Zero-secret example

After bootstrap, one script runs the same question two ways. It starts three small containers beside the lab: a "legacy" agent with a database login in `.env`, an agent with none, and a one-shot stand-in for the identity provider. The long account, with the output of a real run, is [Zero-secret MCP](../examples/zero-secret-mcp/README.md).

```bash
./examples/zero-secret-mcp/run.sh
./examples/zero-secret-mcp/run.sh --with-ollama   # a model picks the tool
```

**Expect:** six scenes, a closing scan, and a final line. The legacy agent connects and the scan of its container finds the login (`RESULT scan found 2`). Alice's call returns `RESULT allow Pay invoice 4411`. The Vault role it used has `0 rows in pg_roles`. Bob's exchange ends `RESULT refused exchange caller denied. engineering has no allowed_group on tool:console`. An agent that signs a person with a guessed key ends `RESULT refused exchange invalid subject token`, and the audit file has a line for it. So does a workload token SPIRE did not issue. The scan of the zero-secret agent ends `RESULT scan clean`. The last line is `PASS`. The script exits 0 only on that line.

The example does not change the lab. It adds `examples/zero-secret-mcp/compose.yml` on top of the root compose file and removes its own containers when it ends. What a scan can and cannot show is in that README, under "What this does not prove".

## Two versions: DPoP on and off

`BIND_DPOP` selects the bound token or the bearer token. Default bootstrap sets it on. The gateway reads `conf/demo/gateway.env`. The Ask page and the planner read `conf/demo/web.env`. Both files carry the same switch.

```bash
./scripts/bind-dpop.sh status
./scripts/bind-dpop.sh off
./scripts/bind-dpop.sh on
```

`status` prints the current value. `on` writes `BIND_DPOP=1`. `off` writes `BIND_DPOP=0`. Each write also sets `GATEWAY_HTTP_URL=http://gateway:9090`, then recreates gateway, planner, and web. Reload the Ask tab after the recreate.

| | `BIND_DPOP=1` | `BIND_DPOP=0` |
|---|---|---|
| Exchange | The caller sends a DPoP proof. The gateway writes `cnf.jkt`. `token_type` is DPoP | The caller sends no proof. `token_type` is Bearer |
| `POST /mcp` | `Authorization: DPoP`, a fresh proof, and `X-Workload-SVID` | `Authorization: Bearer` and `X-Workload-SVID` |
| Sequence | Names the bind at exchange | Has no `dpop` hop |
| Alice, Northwind 9800, 31 Dec 2026 | 40 hops. Hop 10 is the bind | 39 hops. Hop 10 is the issued token |
| Planner, same question, 31 Dec 2026 | 54 hops. Hop 9 and hop 24 are the binds | 52 hops |

`./examples/dpop-mcp/run.sh` and `./examples/zero-secret-mcp/run.sh` need binding on. `./scripts/review/all.sh` turns binding on before the DPoP example. The long account is [Plain English](./PLAIN_ENGLISH.md#optional-binding-dpop-on-a-read-and-a-step-up-stamp-on-a-write).

## DPoP binding example

Default bootstrap turns this on. `conf/demo/gateway.env` and `conf/demo/web.env` set `BIND_DPOP=1`. Ask and Record send a DPoP proof. This example needs binding on. After bootstrap:

```bash
./examples/dpop-mcp/run.sh
```

The script mounts the client into the web container and runs three calls. **Expect:** `RESULT allow Pay invoice 4411 DPoP bound`, then `RESULT refused exchange without DPoP ok`, then `RESULT refused mcp with a different DPoP key ok`, then `PASS`. A copied token without the key does not open `POST /mcp`. Binding stays on after `PASS`. The long account is [Plain English](./PLAIN_ENGLISH.md#optional-binding-dpop-on-a-read-and-a-step-up-stamp-on-a-write). `./scripts/review/all.sh` turns binding on, then runs this example after the lab Ask.

## Step-up on a write

Default bootstrap leaves this off. The Record screen does not send a step-up stamp. After bootstrap:

```bash
./examples/step-up-record/run.sh
```

The script turns on `BIND_STEP_UP=1`, starts `syndic-mock-stepup-1` for the duration of the run, and records one invoice with the stamp. **Expect:** `RESULT allow invoice recorded with step-up`, then `RESULT refused approve without step-up ok`, then `RESULT refused step-up for another person or approval ok`, then `PASS`.

`syndic-mock-stepup-1` is not in `docker compose ps` after that `PASS`. The script removes it when it restores the lab. The mock is not a default service. It exists only while this example is running. The Record screen still approves without a stamp. The long account is [Plain English](./PLAIN_ENGLISH.md#optional-binding-dpop-on-a-read-and-a-step-up-stamp-on-a-write). This example is not part of `./scripts/review/all.sh`.

## Trace of the DPoP and step-up examples

The `RESULT` lines are the script. The lasting record is `.state/audit.jsonl`. Ask, Record, and Decisions do not list these calls. The long account, including the six lines from 28 Dec 2026, is [Plain English](./PLAIN_ENGLISH.md#where-the-trace-is-besides-the-scripts).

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

**Expect after both examples:** a `console` block `DPoP proof is required` with hop `dpop`, a block `DPoP proof key does not match the token`, a `record_invoice` allow whose hops include `step-up`, then blocks `step-up token is required`, `step-up token does not name this person`, and `step-up token does not bind this approval`. The successful DPoP `match_invoice` allow sits just before the first DPoP refusal and has no `dpop` hop. Bootstrap starts a new audit file, so the line numbers change.

## Check

Run this inside the gateway container. That process is uid 1003, so SPIRE names it `pay-gateway`, which is the identity Vault logs in.

```bash
docker compose exec -T gateway python -m gateway check
```

From the project directory, `python -m gateway check` runs the same command in this container. The host environment has no PyYAML and is not the gateway workload.

**Expect:** one line per role, then a warning, then `check ok`. On 18 Dec 2026 the lines were `ap-invoice-match`, `ap-product-match`, `ap-receipt-match`, `ap-vehicle-match`, `ap-invoice-record`, `ap-product-record`, and `ap-vehicle-record`, each `minted <role> and revoked, query ran, stamped alice, absent from pg_roles`. The warning is that the `ap.pay` reason `invoice has no purchase order` is not produced by any fixture. Minted means Vault created a Postgres login for that role. The query ran, the session was stamped `alice`, and the login was absent from `pg_roles` before the next line. A lab without the product and vehicle rules prints the invoice and receipt lines only. A missing tuple, a SPIFFE ID other than the gateway's, a role that cannot run its query, or Vault or OpenFGA not answering prints `refuse:` and the last line is `check failed`.

`python -m gateway check --config conf/demo/check.yaml` is the same check with the lab's SPIRE, Vault, ledger, and OpenFGA written out. `conf/real/check.yaml` is that file for the services you already run. A field left out of a config file keeps the gateway's own setting. The fields, the warnings, and the allow and deny list are in [Check](./CHECK.md).

## Review

`./scripts/review/all.sh` runs the laptop proofs in order. Docker has to be running. If the gateway is already up, the script does not bootstrap. `REVIEW_BOOTSTRAP=1` clears `.state/` and starts over. `REVIEW_SKIP_CI=1` skips the unit tests and the image build. After the lab Ask, the script runs `./scripts/bind-dpop.sh on`, then the DPoP example.

| Script | What a pass printed on 18 Dec 2026 |
|--------|-------------------------------------|
| `scripts/review/01-start.sh` | The lab is up, or it runs `./scripts/bootstrap.sh` when the gateway is not |
| `scripts/review/02-lab.sh` | `jwks ok: syndic-obo RS256`, then `alice ok: Pay invoice 4411` |
| `scripts/bind-dpop.sh on` | `BIND_DPOP=1`. Ask and Record send a DPoP proof. The sequence names the bind |
| `examples/dpop-mcp/run.sh` | `RESULT allow Pay invoice 4411 DPoP bound`, then the two DPoP refusals, then `PASS` |
| `scripts/review/03-check.sh` | The seven `minted … stamped alice, absent from pg_roles` lines, the `ap.pay` warning, and `check ok` |
| `scripts/review/04-fail-closed.sh` | `refuse: Vault is unavailable. The call is refused. The refusal is written to the audit line.` and the same sentence for OpenFGA. Each ends `check failed`. The temporary configs are deleted |
| `scripts/review/05-issuer.sh` | `issuer exchange ok`, `hmac refused ok`, `alg none refused ok`, then the lab HMAC path is put back and Alice's question passes again. The issuer is a key served inside the gateway container. It is not Okta and it is not Entra |
| `scripts/review/06-ci.sh` | Thirteen tests, then an image tagged `syndic` |

The account of what is in the image, and what is still open, is [Where this stands](./PRODUCT.md#where-this-stands). The four product steps after this lab are [Future steps](./PRODUCT.md#future-steps). Which of those a free Entra or Okta license can prove is [Free Entra and Okta licenses](./PRODUCT.md#free-entra-and-okta-licenses).

## Stop

`./scripts/down.sh` removes the containers and the volumes. It leaves `.state/` and `.env` on disk. The next `./scripts/bootstrap.sh` deletes both, deletes the OpenFGA sqlite file, and starts clean. Published rules stay in `rules/`. Published tuples stay in `policy/tuples.yaml` and are loaded again. The user file `policy/users.yaml` stays and is what the ask screen reads. Bootstrap does not rewrite it. A model staged for the next start stays in `model/authorization-model.json` and is the file that install uploads. Drafts in `policy/drafts/` and a proposal in `model/proposed.json` are not loaded.
