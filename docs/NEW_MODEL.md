# Adding a model

The Ask, Record, and Decisions screens do not know what an invoice is. They read a connector file. A new kind of row is four pieces, in this order:

1. A table in Postgres.
2. A Vault role that may read that table, and a second role when the Record screen should insert a row.
3. A connector file that holds the SELECT, and the INSERT when there is one.
4. A rule, and the OpenFGA tuples that let accounts payable call the new tools.

The screen does not create the table or the Vault role. Those two stay outside the page, because a person looking at a form should not be able to grant a new database login. `./scripts/add_model.sh` writes the files, applies the table, registers the role, and restarts the gateway and the demo page when they are already up. It then prints the tuple lines and stops. The directory editor publishes those tuples. The controller submits the rule, and the auditor publishes it. The Connectors tab edits the connector after that. `./scripts/build_form.sh` rebuilds the connector form when `ui/src/form.jsx` changes. A new connector file does not need that build. The running page already reads whatever connector files are in the directory.

The person menu on http://127.0.0.1:8787 chooses who is at the screen. Choosing Alice sets User to alice and Role to accounts payable, and the screens are Ask and Record. Choosing Bob sets User to bob and Role to engineering, and the screen is Ask. The controller sees Policy, with Rules and Connectors. The directory editor sees Policy, with Users, Tuples, and Model. The auditor sees Decisions, Policy, and Product. On that Policy screen the rule form is read-only. On Alice's Ask screen, User and Role stay visible, so a person published later can be chosen after Alice is selected. Record posts as Alice.

[Demo entities](#demo-entities) is the script that adds a vehicle, a warehouse, and a contract. [Vehicle, step by step](#vehicle-step-by-step) is that same vehicle by hand. Product, later on this page, is the catalog that is already in the tree. `docs/STEP_BY_STEP.md` is what a question prints after the row exists.

## Demo entities

The stack is already up. `./scripts/bootstrap.sh` started it. Product is already a connector. These three scripts add a different kind of row each. `./scripts/demo/add_all.sh` runs them in order: vehicle, then warehouse, then contract.

```bash
./scripts/demo/vehicle.sh
./scripts/demo/warehouse.sh
./scripts/demo/contract.sh
./scripts/demo/add_all.sh
```

Each script is one call to `./scripts/add_entity.sh`. The five words are the connector name, the noun on the screen, the table, the sample name, and the place the headline uses.

| Script | Command behind it | Record this | Ask this, on this rule |
|--------|-------------------|-------------|------------------------|
| `vehicle.sh` | `vehicle Vehicle vehicles van "in the fleet"` | Record a Vehicle named van. | Is there a vehicle named van? `ap.vehicle` |
| `warehouse.sh` | `warehouse Warehouse warehouses dock "on the map"` | Record a Warehouse named dock. | Is there a warehouse named dock? `ap.warehouse` |
| `contract.sh` | `contract Contract contracts lease "on file"` | Record a Contract named lease. | Is there a contract named lease? `ap.contract` |

One script does the following, and then stops.

1. `./scripts/add_model.sh <name> <Noun> <table> --write` writes the migration, the Vault role, and the connector, applies the table, registers the role, and restarts the gateway and the demo page when they are already up. The table has `id` and `name`. The Postgres role can `SELECT` and `INSERT`. The connector's Record example uses the sample name. `decide` stays empty. `name` is the column a question may filter on.

2. Four lines are appended to `policy/tuples.yaml` when they are not already there. Accounts payable is `allowed_group` on `tool:match_<name>` and `tool:record_<name>`. The AP agent is `executor` on both.

3. `rules/ap.<name>.yaml` is written at version 1. Hit policy is `all`. The condition is `name` present, and the reason is `<name> has no name`. Two fixtures match that decision: the sample name is payable, and an empty name is refused. The answer word is the connector name. The decline words are `compensation`, `payroll`, `salary`, and `staff`.

4. When http://127.0.0.1:8789 is up, and `policy/drafts/tuples.json` is not open, the script submits the whole tuple file as the directory editor and publishes it. The running store, `policy/tuples.yaml`, and `policy/users.yaml` are that publish. A tuple draft that is already open is left alone, and the status line says so. When the policy screen is down, the files stay on disk and the next bootstrap loads them.

5. When the gateway is up, it reads every file in `rules/`. A fixture that fails deletes `rules/ap.<name>.yaml` and leaves the table and the connector. A file that passes is loaded into the gateway and into the demo page. The Rule menu lists `ap.<name>` after that.

The script stops if `connectors/<name>.yaml` already exists. It does not record a row. It does not run `./scripts/build_form.sh`. The form already reads a new connector file.

On http://127.0.0.1:8787 choose `alice · accounts payable`. Record lists the new noun. Send the record sentence. The first row is id 1 when the table is empty. The card says the noun and the id were recorded. `payable` is not on that card. On Ask, choose the new rule and send the question. The card shows `payable` true and the headline from the rule. A name that was never recorded uses the rule's missing headline.

## Vehicle, step by step

This is `./scripts/demo/vehicle.sh` done by hand. The stack is already up. The command in each step stops where that step stops. The script above runs them together.

### 1. Create the table, the Vault role, and the connector

```bash
./scripts/add_model.sh vehicle Vehicle vehicles --write
```

The first word is the connector name. It becomes `connectors/vehicle.yaml`, the tool `match_vehicle`, and, because of `--write`, the tool `record_vehicle`. The second word is the noun on the screen, Vehicle. The third word is the table, `vehicles`.

The command writes a table with `id` and `name`, a Postgres role `ap_vehicle` that can `SELECT` and `INSERT`, Vault roles `ap-vehicle-match` and `ap-vehicle-record`, and the connector. It applies the migration, registers the Vault roles, and restarts the gateway and the demo page when they are already up. `decide` in the connector is empty. `name` is the column a question may filter on. A table with more columns is an edit of the migration before this command, or a later migration. This walk uses `id` and `name`.

The command prints four tuple lines and stops. It does not publish them, and it does not write a rule.

### 2. Let accounts payable call the two tools

On http://127.0.0.1:8787 set the person to `openfga · directory`. Open Policy, then Tuples. Add these four lines, press Submit for review, then Publish.

```yaml
- user: group:accounts-payable
  relation: allowed_group
  object: tool:match_vehicle
- user: agent:ap-agent
  relation: executor
  object: tool:match_vehicle
- user: group:accounts-payable
  relation: allowed_group
  object: tool:record_vehicle
- user: agent:ap-agent
  relation: executor
  object: tool:record_vehicle
```

Paste the same four into `policy/tuples.yaml`. The running lab uses the tuples published on the screen. The next bootstrap loads the file.

### 3. Submit a rule

Set the person to `controller · rules`. Open Policy, then Rules, then New rule.

On Rule, set Id to `ap.vehicle`, Tool to `match_vehicle`, Version to `1`, Record to `vehicle`, and Corpus to `ap`. Question is `Is this vehicle in the fleet?` Answer words are `vehicle`. Decline words are `compensation, payroll, salary, staff`.

On Wording, set Clause to `A named vehicle is in the fleet.` Decline is `No accounts-payable passage is close enough. This corpus does not include payroll.` When payable is `Vehicle {vehicle_id} is in the fleet`. When refused is `Vehicle {vehicle_id} has no name`. When missing is `No vehicle matched`. When unnamed is `The question did not name a vehicle`. When declined is `Outside accounts payable`. Questions is one line: `Is there a vehicle named van?`

On Decision, Hit policy stays `all`. One condition: Field `name`, Op `present`, Reason when it fails `vehicle has no name`. The reason box has to be filled. An empty reason is `ap.vehicle.yaml has a condition the evaluator does not know`.

On Fixtures, two rows. The first is named `van`, payable checked, reason empty, vehicle id `1`, name `van`. The second is named `blank`, payable unchecked, reason `vehicle has no name`, vehicle id `2`, name empty. Submit for review runs these rows. A fixture that disagrees stays a draft, and the red line is the decision the row produced. Set the checkbox and the reason box to that decision and submit again.

The left side then marks `ap.vehicle` in review. Ask still has no vehicle rule. The draft is `policy/drafts/rules/ap.vehicle.json`.

### 4. Publish the rule

Set the person to `auditor · decisions`. Open the same rule. The form is read-only. Press Publish. The status line names version 1 and says the running gateway is using it. The file is `rules/ap.vehicle.yaml`.

### 5. Record a vehicle, then ask

Set the person to `alice · accounts payable`. Choosing Alice sets User to alice and Role to accounts payable. Open Record. The menu lists Vehicle. Send `Record a vehicle named van.` The table is empty, so the card reads `Vehicle 1 recorded`. `payable` is not on this card.

Open Ask. Choose `ap.vehicle`. Send `Is there a vehicle named van?` The card shows `payable` true, the name van, and `Vehicle 1 is in the fleet`. The query line filters `name`. A name that was never recorded uses `No vehicle matched`.

The Connectors tab can edit `connectors/vehicle.yaml` after this. Saving there reloads the gateway. `./scripts/build_form.sh` is for a change to `ui/src/form.jsx`. A new connector does not need it.

## What you type

Postgres, Vault, and the gateway have to be up. Bootstrap starts them.

A product list, read only:

```bash
./scripts/add_model.sh product Product products
```

The same list, and a Record screen that can insert a row:

```bash
./scripts/add_model.sh product Product products --write
```

The first word is the connector name. It is lowercase. It becomes `connectors/product.yaml`, the tool `match_product`, and, with `--write`, the tool `record_product`. The second word is the noun the screen shows, `Product`. The third word is the table name, `products`.

The command stops if `connectors/product.yaml` already exists. It does not write a rule, and it does not publish the tuples. A half-finished rule would stop the gateway from starting. `./scripts/new_model.sh` is the same files without the migration or the Vault registration. Use it only when those two have to be run later, by hand.

## What the script writes

A migration, `db/migrations/<timestamp>_product.sql`:

- a table `products` with `id` and `name`
- a Postgres role `ap_product` that can connect and `SELECT` that table
- with `--write`, that role can also `INSERT`
- a grant so the Vault user can hand `ap_product` to a short-lived login

A Vault policy and the two SQL statements Vault runs when it creates and drops that login:

- `policies/ap-product-match.hcl`
- `policies/ap-product-match.creation.sql`
- `policies/ap-product-match.revocation.sql`
- one new line in `policies/roles.list`

With `--write`, the same three files for `ap-product-record`, and a second line in `policies/roles.list`. Both roles use the group `ap_product`. The match login and the record login are different. The record login is the one that can insert, because the migration granted `INSERT` to the group. On a read-only model the group can only `SELECT`.

A connector, `connectors/product.yaml`. The read side selects `id` as `product_id` and `name`. `decide` is empty, so a later rule can judge any selected column except `name`, which is the column a question may filter on. With `--write` the file also has a write block: the sentence fills `name` and, when it gives one, `product_id`. A missing id is assigned with `MAX(id) + 1` under lock `100`.

Change the migration before you apply it when the real table has more columns. The scaffold is a starting table, not the invoice shape. The invoice migration is the long example: `db/migrations/20261210120000_ledger.sql`.

## Apply the table

`./scripts/add_model.sh` runs this. Run it yourself only after `./scripts/new_model.sh` alone.

Postgres has to be running. The lab's `./scripts/bootstrap.sh` starts it and then runs this. On a lab that is already up:

```bash
./scripts/migrate.sh
```

That script finds the Docker network of `syndic-postgres-1` and runs `amacneil/dbmate:2.26.0`. dbmate reads `db/migrations`, applies every new file in order, and records the names in a `schema_migrations` table. It does not dump a schema file. A migration is one `-- migrate:up` section and one `-- migrate:down` section.

Do not run this against a database that was created by the old `postgres/init.sql` and has no `schema_migrations` table. The statements would try to create roles and tables that already exist. The next `./scripts/bootstrap.sh` deletes the volume and applies the migrations on an empty database. `postgres/init.sql` is only a pointer now. Compose does not mount it.

## Register the Vault role

`./scripts/add_model.sh` runs this after the migration. Run it yourself only after `./scripts/new_model.sh` alone.

```bash
./scripts/setup_vault.sh
```

The script reads every line in `policies/roles.list`. A line is the role name, the creation SQL file, and the revocation SQL file, for example:

```text
ap-product-match ap-product-match.creation.sql ap-product-match.revocation.sql
```

It writes each policy, sets the gateway's JWT role so its token can read all of those roles, and sets the database engine's allowed roles to the same list. Then it mints one credential for each role and revokes it, which is the check that the SQL works. Run it again after you add a line. It replaces the previous list, so the older roles stay included.

This needs `.state/jwt-pub.pem`, which bootstrap writes. The lab user is `vault` with password `vault-lab-password`, a lab stand. The migration creates that user. Setup has to run after the migration.

## Let accounts payable call the tool

On the demo page, set the person to `openfga · directory`. Policy is the screen that remains. Open Tuples. Add these two, submit them, and publish them. `product` is the name you passed to the script. The controller's Policy screen has Rules and Connectors. Tuples is the directory editor's screen.

```yaml
- user: group:accounts-payable
  relation: allowed_group
  object: tool:match_product
- user: agent:ap-agent
  relation: executor
  object: tool:match_product
```

`--write` is the fourth argument of `./scripts/add_model.sh`. Without it the command creates one tool, `match_product`, and Ask uses that tool to read. With it the command also creates `record_product`, and the Record screen uses that tool to insert. OpenFGA keeps a separate permission for each tool. A read-only connector, such as the product file before a write block is added, publishes only the two `match_product` lines. Add the record tool as well when the file has a write block:

```yaml
- user: group:accounts-payable
  relation: allowed_group
  object: tool:record_product
- user: agent:ap-agent
  relation: executor
  object: tool:record_product
```

Publish writes the running OpenFGA store. A new lab start loads `policy/tuples.yaml` again, so paste the same lines into that file when the tuples should survive the next bootstrap. The script prints the lines. It does not edit `policy/tuples.yaml`.

## Publish a rule

Set the person to `controller · rules`. On the Rules tab, set `record` to `product` and `tool` to `match_product`, then submit the rule. Set the person to `auditor · decisions` and publish that submitted copy. Submit writes `policy/drafts/rules/ap.product.json` and leaves `rules/ap.product.yaml` as it was. Ask keeps evaluating the published file until Publish says the running gateway is using the new version.

The rule's conditions name columns from the connector. Any column the rule uses to set payable goes in `decide` in the connector. A column in `decide` cannot also be in `identify`. `identify` is what a question may filter on. `decide: []` is valid until the rule needs a column. The version has to be greater than the published version when the conditions change. A change that is only fixtures can keep the version.

Hit policy `all` means every condition has to hold. Each condition that fails adds its reason, in the order the conditions are listed. A fixture is a sample row plus the `payable` flag and the reasons that row must produce. Submit runs the evaluator on those rows. The checkbox and the reason box have to match the decision. The reason box is comma-separated when a row fails more than one condition. Submit stops at the first fixture that disagrees and prints `ap.product.yaml fixture <name> failed:` followed by the decision it computed. An empty reason on a condition prints `ap.product.yaml has a condition the evaluator does not know`. The operator `in` is known. The empty box is the failure. The same sentences are in [Plain English](./PLAIN_ENGLISH.md#when-a-condition-or-a-fixture-is-refused).

The gateway reads connector files when its process starts. `./scripts/add_model.sh` restarts the gateway and the demo page when they are already up. After `./scripts/new_model.sh` alone:

```bash
docker compose restart gateway web
```

A later edit on the Connectors tab does not need that restart. Save reloads the gateway and the demo process.

## The Connectors tab

Policy, then Connectors. The controller picks Invoice or Receipt, or New connector, and saves. The form is JSON Forms. `connectors/connector.schema.json` is the shape of the form. The Python parser is the check that decides whether the file is kept. A save that the parser refuses does not replace the file.

Save writes `connectors/<name>.yaml`, keeps the previous text under `history/`, and tells the gateway and the demo process to read the directory again. The status line says the file was saved and the gateway reloaded. The table and the Vault role still have to exist before a question can read the new file.

The form is built on the machine that edits the page, then committed, so the running image does not need Node and does not load the form from a network:

```bash
./scripts/build_form.sh
```

That installs the packages under `ui/` and writes `web/publish/connector-form.js`. Run it again after you change `ui/src/form.jsx`. `ui/node_modules` is not part of the repository.

Leave the write tool blank on a read-only connector. The save drops an empty write block. Receipt is that shape.

## The write block, in the words the file uses

A write has a tool name, a Vault role, a table, a description, the sentence the Record screen shows, a headline, a probe, examples, columns, optional checks, an optional assign, and an insert.

The headline uses the id column in braces: `Product {product_id} recorded`.

The probe is one `SELECT` with no `%s`. The check runs it and does not insert. `SELECT id FROM products LIMIT 1` is enough to prove the role can read the table.

A column is `text`, `number`, or a whole number. In the file a whole number is `type: number` plus `integer: true`. A number has to be greater than zero and at most one trillion. A whole number has to be 1 or more. Text is at most 80 characters. `required: true` means the sentence has to include it. `assign: true` means the gateway fills it when the sentence omits it. Only one column can be assigned, and it has to be an optional whole number.

A hint is the instruction the model reads. When the hint sits inside `{name: amount, hint: a number, without a currency sign}` the comma splits the YAML. Quote it:

```yaml
- {name: amount, label: Amount, type: number, required: true, hint: "a number, without a currency sign"}
```

A check is a `SELECT` that has to return a row. `bind` lists the column names for each `%s`, in order. `missing` is the sentence when there is no row. `into` keeps columns from that row under new names the insert can use. `when` skips the check unless that column was filled. `same` refuses the row when two values differ. The invoice file looks up the vendor name and checks that a purchase order belongs to that vendor. Copy that block when the new table needs the same kind of step. The scaffold's `--write` path has no checks, because `products` has no other table to look up.

`assign` holds the column name, a lock number, and a `SELECT` that returns the next id. The lock is an advisory lock so two records do not take the same number. Pick a lock that no other connector uses. Invoice uses `4410`. The scaffold uses `100`.

`insert` is one `INSERT` with `%s` placeholders. `bind` names the values. `duplicate` is the sentence when the id is already there. The caller never sends the SQL. The file is the SQL.

## What a question can do after this

Ask can use the new rule once the tuples are published and the gateway has loaded the connector. Record lists the connector only when the file has a write block. Decisions shows the row the gateway read, with the labels from the file.

Payroll is unchanged. It has no connector and no reader tuple.

## Product, step by step

This is the worked path for a catalog of products: add a row on Record, then look it up on Ask. The screens do not know the word product. They read `connectors/product.yaml`. A question may name only `name`. `product_id` is the row's id. It is not a column a question may filter on, so "Product 1" does not find a row.

`./scripts/add_model.sh product Product products --write` is the command when `connectors/product.yaml` does not exist yet. It writes the table, `SELECT` for `ap_product`, the Vault roles, and a connector with a write block, applies the migration, and registers the roles. Record lists Product after the gateway restarts. If `connectors/product.yaml` already exists, do not run the command again. It stops rather than overwrite the file. Edit the files in place. Leave a migration dbmate has already applied alone. A later file grants `INSERT`. The steps below are that later edit, and the two publishes the command does not do.

### 1. Let the product role insert

Create `db/migrations/20261210190000_product_insert.sql` when the first product migration has already been applied:

```sql
-- migrate:up

GRANT INSERT ON TABLE products TO ap_product;

-- migrate:down

REVOKE INSERT ON TABLE products FROM ap_product;
```

If the first migration has not been applied yet, change its grant to `GRANT SELECT, INSERT ON TABLE products TO ap_product` and do not add a second file. Then:

```bash
./scripts/migrate.sh
```

`ap_product` can `SELECT` and `INSERT`. The match login and the record login both use that role.

### 2. Register a Vault role for the insert

`policies/ap-product-record.hcl` allows a read of `database/creds/ap-product-record` and an update of `sys/leases/revoke`, the same shape as `policies/ap-product-match.hcl`.

`policies/ap-product-record.creation.sql`:

```sql
CREATE ROLE "{{name}}" WITH LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}' INHERIT;
GRANT ap_product TO "{{name}}";
```

`policies/ap-product-record.revocation.sql` revokes `ap_product` from `"{{name}}"` and drops that role. Add one line to `policies/roles.list`:

```text
ap-product-record ap-product-record.creation.sql ap-product-record.revocation.sql
```

```bash
./scripts/setup_vault.sh
```

The last lines include `minted ap-product-record` and `revoked`. The older roles stay in the list.

### 3. Teach the connector how to insert

Append a `write` block to `connectors/product.yaml`. The tool is `record_product`, the Vault role is `ap-product-record`, and the table is `products`. The headline is `Product {product_id} recorded`. The probe is `SELECT id FROM products LIMIT 1`. One example is `Record a product named pallet.` The columns are `name` (text, required) and `product_id` (a whole number, assigned when the sentence omits it). Assign uses lock `100` and `SELECT COALESCE(MAX(id), 0) + 1 FROM products`. The insert is `INSERT INTO products (id, name) VALUES (%s, %s)` bound to `product_id` and `name`. Invoice uses lock `4410`. Pick a lock no other connector uses.

### 4. Allow accounts payable to call both tools

On Policy, set the person to auditor. On Tuples, add the four lines from [Let accounts payable call the tool](#let-accounts-payable-call-the-tool), submit them, and publish them. `match_product` is the lookup. `record_product` is the insert. Paste the same four into `policy/tuples.yaml` so the next bootstrap keeps them. The running lab uses the tuples published on the screen.

### 5. Publish a rule that looks a product up

`rules/ap.product.yaml` is version 4. The id is `ap.product`, the tool is `match_product`, the record is `product`, and the corpus is `ap`. Hit policy is `all`. The condition is `name` present, reason `product has no name`. The question finds the row by name. The rule sets `payable` true when that name is present. `decide` stays empty because `name` is the column the question is allowed to filter on. The headlines are `Product {product_id} is in the catalog`, `Product {product_id} has no name`, `No product matched`, and `The question did not name a product`. One ask is `Is there a product named pallet?` The answer words include `product`. The same decline words as the other rules keep payroll closed.

Three fixtures are in the file. A row named pallet, product id 1, is payable and has no reasons. A row with no name, product id 2, is refused with `product has no name`. A row named tank1, product id 3, is payable and has no reasons, because a present name passes the only condition. The tank1 fixture is a sample row for that check. It is not a second condition, and it is not a row in the `products` table. Bootstrap does not insert any of these rows.

The controller enters the rule on the Rules tab and submits it. The auditor publishes it. A file in `rules/` is the published rule either way. A fixture that fails stops the gateway from loading the directory, and the previous file stays.

### 6. Load the files

```bash
docker compose restart gateway web
```

### 7. Add a product, then look it up

Open http://127.0.0.1:8787. The person menu reads `alice · accounts payable`. Choosing Alice sets User to alice and Role to accounts payable. On Record, choose Product. The products table is empty until a sentence is recorded. These sentences record a row:

- Record a product named pallet.
- record a product named iPhone
- Record product 7 named crate.

The model returns a JSON object, `name` and `product_id`. A missing id is null, and the gateway assigns the next number under lock `100` after approval. The screen then calls `record_product`. The first call returns the fields and waits. Approve write stores the row. The card for a stored row has the headline `Product 1 recorded`, the mark `product recorded`, the name, the tool `record_product`, the workload `spiffe://syndic.example/workload/ap-agent`, and the line `Row written. Credential revoked before the result returned.` The model note is `The model filled in the fields. This screen called record_product.` `payable` is not on this card. The gateway log is first `record_product pending approval`, then `record_product 1 recorded=True role revoked`.

A sentence that names no product, such as `hello`, returns `Nothing was written`, the mark `product not recorded`, and `Not contacted. The ledger was not opened.` The model note says the name was not given. Older cards stay on the page above the new one. Refresh the page to see only the latest send.

On Ask, choose `ap.product` and send `Is there a product named pallet?` The card shows `payable` true, the name pallet, and `Product 1 is in the catalog` when that row was the one recorded and the published rule is the name-present check. Use the stored spelling. `iPhone` and `iphone` are different names. A name that was never recorded uses `No product matched` and does not set `payable`.

The query on the card is the connector's filter, built from the question. A question that contains `pallet` can become `lower(row.name) LIKE '%pallet%'`. A stored name `pallet123` matches that filter and comes back as a row. The rule then runs on that row. With the published condition, a present name is payable, so the card can read `Product 1 is in the catalog` for `pallet123`. An `in` condition, after it has been published, runs on the same row and can set `payable` false. The `SELECT` stays the filter the question produced.

The Connectors tab can edit `connectors/product.yaml` after the file exists. `./scripts/build_form.sh` rebuilds that form when `ui/src/form.jsx` changes. The running page loads `web/publish/connector-form.js` and does not need Node. Saving there reloads the gateway. It does not create the table or the Vault role.

## Changing a condition

This is the path for editing `ap.product` after it is already published. The person for the edit is `controller · rules`. The person for Publish is `auditor · decisions`. Raise the version when the conditions change. The published file in this tree is version 4, so the next condition change is version 5.

Add a second condition on Decision: field `name`, operator `in`, value `tank1`, reason `product is not tank1`. Hit policy stays `all`, so a row has to have a name and that name has to be in the list. Save draft writes the draft and does not run the fixtures. Submit for review runs them.

An empty reason box stops the submit with `ap.product.yaml has a condition the evaluator does not know`. Type the reason and submit again.

The pallet fixture then fails. The red line is `ap.product.yaml fixture pallet failed:` and the decision is `payable` false, reasons `product is not tank1`, product id 1, name `pallet`. The fixture still has `payable` checked and an empty reason. Uncheck `payable` and type `product is not tank1` in the reason box beside that checkbox.

Submit again. The next line names the blank fixture. Its name is empty, so both conditions fail. The reasons are `product has no name, product is not tank1`, in that order. Put that whole line in the blank row's reason box. Leave the tank1 fixture payable with an empty reason: the name `tank1` is present and it is in the list.

Submit again. The left side marks `ap.product` "in review". The draft is `policy/drafts/rules/ap.product.json` with status `pending_review`. Ask still answers from version 4 of `rules/ap.product.yaml`. A question about pallet can still come back payable. Switch to the auditor and press Publish. The status line names the new version and says the running gateway is using it. Ask the question again. A row whose name is `pallet` or `pallet123` comes back `payable` false with the reason `product is not tank1`. The query line can still say `LIKE '%pallet%'`. That is the filter. The condition ran after the row came back.

Removing the `in` condition is the same check the other way. The pallet row is payable again, and the reasons list is empty. The fixture that still expects `product is not tank1` fails, and the red line shows `payable` true. Check `payable` on the pallet row and clear its reason. On the blank row, leave only `product has no name`. The tank1 fixture can stay: a present name passes. Raise the version, submit, and have the auditor publish. The running file again has one condition, `name` present.
