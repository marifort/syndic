# Adding a model

The Ask, Record, and Decisions screens do not know what an invoice is. They read a connector file. A new kind of row is four pieces, in this order:

1. A table in Postgres.
2. A Vault role that may read that table, and a second role when the Record screen should insert a row.
3. A connector file that holds the SELECT, and the INSERT when there is one.
4. A rule, and the OpenFGA tuples that let accounts payable call the new tools.

The screen does not create the table or the Vault role. Those two stay outside the page, because a person looking at a form should not be able to grant a new database login. `./scripts/new_model.sh` writes the files. `./scripts/migrate.sh` applies the table. `./scripts/setup_vault.sh` registers the role. The Connectors tab edits the connector after that.

## What you type

A product list, read only:

```bash
./scripts/new_model.sh product Product products
```

The same list, and a Record screen that can insert a row:

```bash
./scripts/new_model.sh product Product products --write
```

The first word is the connector name. It is lowercase. It becomes `connectors/product.yaml`, the tool `match_product`, and, with `--write`, the tool `record_product`. The second word is the noun the screen shows, `Product`. The third word is the table name, `products`.

The script stops if `connectors/product.yaml` already exists. It does not write a rule. A half-finished rule would stop the gateway from starting.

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

Postgres has to be running. The lab's `./scripts/bootstrap.sh` starts it and then runs this. On a lab that is already up:

```bash
./scripts/migrate.sh
```

That script finds the Docker network of `syndic-postgres-1` and runs `amacneil/dbmate:2.26.0`. dbmate reads `db/migrations`, applies every new file in order, and records the names in a `schema_migrations` table. It does not dump a schema file. A migration is one `-- migrate:up` section and one `-- migrate:down` section.

Do not run this against a database that was created by the old `postgres/init.sql` and has no `schema_migrations` table. The statements would try to create roles and tables that already exist. The next `./scripts/bootstrap.sh` deletes the volume and applies the migrations on an empty database. `postgres/init.sql` is only a pointer now. Compose does not mount it.

## Register the Vault role

```bash
./scripts/setup_vault.sh
```

The script reads every line in `policies/roles.list`. A line is the role name, the creation SQL file, and the revocation SQL file, for example:

```text
ap-product-match ap-product-match.creation.sql ap-product-match.revocation.sql
```

It writes each policy, sets the gateway's JWT role so its token can read all of those roles, and sets the database engine's allowed roles to the same list. Then it mints one credential for each role and revokes it, which is the check that the SQL works. Run it again after you add a line. It replaces the previous list, so the older roles stay included.

This needs `.state/jwt-pub.pem`, which bootstrap writes. The lab user is `vault` with password `vault-lab-password`. The migration creates that user. Setup has to run after the migration.

## Let accounts payable call the tool

On the Policy screen, open Tuples. Add these two and publish them. `product` is the name you passed to the script.

```yaml
- user: group:accounts-payable
  relation: allowed_group
  object: tool:match_product
- user: agent:ap-agent
  relation: executor
  object: tool:match_product
```

With `--write`, add the record tool as well:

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

On the Rules tab, the controller saves a rule and the access reader publishes it. Set `record` to `product` and `tool` to `match_product`. The rule's conditions name columns from the connector. Any column the rule uses to set payable goes in `decide` in the connector. A column in `decide` cannot also be in `identify`. `identify` is what a question may filter on. `decide: []` is valid until the rule needs a column.

The gateway reads connector files when its process starts. After the script writes a new file:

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
