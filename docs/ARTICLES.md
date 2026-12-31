# Articles

Fourteen drafts for LinkedIn. Each section is one article: copy from the title through the repository link. Above each title is the cover. Upload that picture as the article header. LinkedIn does not render Mermaid. The paste-ready copy, the exported figures, and the steps for placing a figure in the middle of the text are in [Publishing](./linkedin/PUBLISHING.md). The words in a figure name the product that does each step.

The main article is the map. A reader can share it with no setup. The thirteen that follow do not retell it. Each one opens on the piece the main article only names.

| Order | Article | What it adds |
|-------|---------|----------------|
| Main | [The database password: Vault, SPIFFE, OpenFGA, and MCP](#password) | Why the gateway is required, the five tools, where the configuration lives, and the steps |
| First | [Every call has two names on it: SPIFFE and OpenFGA](#two-names) | The person's assertion, the two SPIFFE audiences, and the two OpenFGA relationships a token requires |
| Second | [The model writes the sentence: Ollama names the filter, Vault stays with the gateway](#rule) | Identify columns and decide columns, the shipped checks, and how a file gets published |
| Third | [One question, after the door opens: OpenFGA, then Vault](#question) | The Northwind call, in order, and what one audit line stores |
| Fourth | [Recording stores the row: MCP, OpenFGA, and Vault](#record) | Inserting an invoice or a product. `payable` waits for a later question |
| Fifth | [One image: SPIRE, Vault, OpenFGA, and the model](#image) | Which process SPIRE names, what you keep, and what is not in this tree |
| Sixth | [Adding a new kind of row to Syndic: a script, then OpenFGA, Vault, and SPIRE files you keep](#entity) | Who applies the table, who publishes tuples, who submits the rule, and what `conf/real/` replaces |
| Seventh | [The agent asks, the gateway decides: who defines each setting in MCP, OpenFGA, and Vault](#owner) | What the agent may decide, what only the gateway decides, who owns each file, and who may change it |
| Eighth | [The agent proposes, a person approves: write approval, single-use tokens, and a two-agent chain](#approve) | Why a write waits for the person, why a write token writes once, and whose name is on a call two agents share |
| Ninth | [One call on the Ask screen: thirty-nine hops from the question to the sentence](#hops) | How to read the lab sequence: eight lanes, green allowed, red refused, and the six stages of one payable invoice |
| Tenth | [Where the sequence stops: Bob, the closed payroll memo, and the auditor's file](#stops) | The same screen on a refusal, a decline, and a planner chain, and why the auditor still opens the signed file |
| Eleventh | [One write on the Record screen: thirty hops from the prompt to the inserted row](#record-hops) | How to read the Record sequence: the wait at hop 19, Approve, Deny, and Replay |
| Twelfth | [Binding the exchanged token: DPoP on POST /mcp](#binding) | Why a stolen pair of two-minute tokens can still replay a read, and what the lab DPoP example adds |
| Thirteenth | [Binding the person on a write: a step-up stamp before Approve](#step-up) | RFC 9470 step-up, why Approve from the same agent is not a person-proof, the lab stamp, and the Entra or Okta token that replaces it |

The specification is [Product](./PRODUCT.md). The call itself is [Plain English](./PLAIN_ENGLISH.md). The questions are [Use cases](./USE_CASES.md).

<a id="password"></a>

Cover: [header-password.jpg](./headers/header-password.jpg)

## The database password should be gone before the answer comes back: Vault, SPIFFE, OpenFGA, and MCP

This is the main article.

A clerk asks whether an invoice can be paid. An agent is ready to answer. The access team will allow that only when they can see who asked, which program called, which written rule applied, and that the database password was gone before the answer came back.

**Syndic** is the accounts-payable gateway in front of that agent. The agent calls it over MCP, the Model Context Protocol. Syndic checks the person and the program, runs the published rule, reads the ledger with a password it gives back before the answer leaves, and writes the decision down. It is required because those four facts are what the review signs off. The image does not contain Vault, Postgres, the model, or the ERP. You point Syndic at the ones you already run.

If Syndic is not there, the company has two ordinary choices. Leave the check on the clerk's desk, so the agent never goes live. Or give the agent a database login that is still valid after the question is over, plus a log that cannot tie the answer to the person, the rule, and the row. The review stops on either choice. The invoice work goes back to the person, and the agent stays switched off.

The picture is the concept. A person asks through an agent. Syndic is the gateway that call has to pass. It records who asked, which program called, and which written rule applied, and it reads the ledger with a password that is gone before the answer leaves. A published rule sets `payable`. The model writes the sentence. The ERP pays after a person acts.

```mermaid
flowchart TD
  ask["A person asks<br/>through an agent"]
  door["Syndic,<br/>accounts-payable<br/>gateway"]
  names["Who asked,<br/>and which<br/>program called"]
  rule["A published rule<br/>sets payable"]
  ledger["The ledger is read.<br/>The password is<br/>gone before<br/>the answer"]
  words["The model writes<br/>the sentence"]
  pay["The ERP pays<br/>after a person<br/>acts"]
  ask --> door
  door --> names
  door --> rule
  door --> ledger
  names --> words
  rule --> words
  ledger --> words
  words --> pay
```

Syndic ships as one image and two processes. The gateway answers the question, on port 9090. It is the only process that may log in to Vault. The Rules process, on port 8789, is where a controller submits the file and an auditor publishes it. That process cannot borrow a database password. A demo page on port 8787 stays in the image so the questions can be shown. Your agent takes those calls.

What the gateway includes starts as five tools. None of them pays a vendor. A new connector adds the tools for that row.

- `search_policy` returns the clause from the rule you named, or the decline. A question about staff pay does not open the payroll file, and the ledger is not read.
- `match_invoice` reads the invoice and sets `payable` from the published rule. The database login is revoked before that result returns.
- `match_receipt` does the same for a goods receipt.
- `record_invoice` inserts an invoice, after the person approves the fields. `payable` waits for a later question.
- `list_decisions` returns the audit lines to the auditor. The password is not in them.

A product catalog is the worked addition. `match_product` reads a product by name. `record_product` inserts one. The same pattern fits the next table: `match_<name>` for the question, and `record_<name>` when the Record screen should insert. The steps are [Adding a model](./NEW_MODEL.md#product-step-by-step).

The caller cannot send SQL. The connector file holds the query, and the insert when there is one. The model may name a filter, vendor or amount or description or a product name. On Record it returns a JSON object of the write columns. `tools/list` publishes which columns a filter may name, so the agent needs no connector file, and the gateway checks every filter again. Who defines each setting, and who may change it, is [The agent asks, the gateway decides](#owner). The screen calls the tool. The rule sets the flag. In the lab the model is **Ollama** running **qwen2.5:7b**. Your model server takes that place. If the model is down, `payable` is still there. The missing piece is the wording.

The configuration is the repository, not a screen full of secrets. Each piece has a file, and a question reads the published copy.

- **Rules** live in `rules/`. `ap.pay.yaml` pays an invoice. `ap.receive.yaml` accepts a goods receipt. `ap.product.yaml` says a named product is in the catalog. The gateway loads that directory at `RULES_DIR`. How a file is published is [The model writes the sentence](#rule).
- **Connectors** live in `connectors/`. `invoice.yaml` and `receipt.yaml` hold the query and the Vault role for that one read. `product.yaml` is the same shape for a catalog, and its write block holds the insert. The gateway mounts that directory at `CONNECTORS_DIR`. The Connectors tab edits the file. Which columns a filter may name is the same article.
- **Who may call** lives in `model/authorization-model.json` and `policy/tuples.yaml`. Install loads both into OpenFGA. The relationships are [Every call has two names on it](#two-names).
- **Where the gateway looks** lives in `conf/gateway.env.example`: Vault, OpenFGA, Postgres, SPIRE, the rule directory, and the audit file. `conf/demo/` fills that list for the laptop. `conf/real/` is the same list for the services you already run. The database password is not in either file.
- **The decision** lives in the gateway's audit file. What one line stores is [One question, after the door opens](#question).

The picture is the architecture. The repository holds the rules, the connectors, who may call, and where the gateway looks. The image runs the gateway and the Rules process. The demo page is in that image so the questions can be shown. Your agent takes those calls. The identity provider, SPIRE, OpenFGA, Vault, Postgres, and the model stay outside. The gateway is the only process that logs in to Vault. The audit file is the line it writes. Nothing in the image pays a vendor. Which program SPIRE names, and what this tree leaves out, is [One image](#image).

```mermaid
flowchart TD
  subgraph repo ["Repository"]
    rulesF["rules/<br/>published YAML"]
    connF["connectors/<br/>the SELECT"]
    authF["model and tuples<br/>who may call"]
    envF["conf/<br/>where the<br/>gateway looks"]
  end
  subgraph image ["Syndic image"]
    gw["Gateway<br/>port 9090.<br/>Logs in to Vault"]
    rulesP["Rules process<br/>port 8789.<br/>Publishes YAML.<br/>No database<br/>password."]
    demo["Demo page<br/>port 8787.<br/>Stand-in for<br/>your agent"]
  end
  idp["Identity<br/>provider"]
  spire["SPIRE"]
  fga["OpenFGA"]
  vault["Vault"]
  pg["Postgres"]
  model["Model server"]
  agent["Your agent"]
  audit["Audit file<br/>one line per<br/>question"]
  rulesP --> rulesF
  rulesF --> gw
  connF --> gw
  envF --> gw
  authF --> fga
  demo --> gw
  idp --> agent
  spire --> agent
  spire --> gw
  agent --> gw
  agent --> model
  gw --> fga
  gw --> vault
  gw --> pg
  gw --> audit
```

Standing it up is five steps.

1. Build the image, `docker build -t syndic .`. Run the gateway and the Rules process from it.
2. Point the variables at the identity provider, the workload identity, OpenFGA, Vault, and Postgres you already run.
3. Run `python -m gateway install`. It writes the authorization model and the tuples, then checks them.
4. Mount `rules/` and `connectors/`. On the Rules tab, publish a rule. The fixtures have to pass. If they fail, the previous file keeps running and the gateway does not go empty.
5. Your agent calls the gateway: a token for the person and the program, then the tool. The demo page can show the same questions first.

The advantage of the design is the split. **HashiCorp Vault** lends a temporary Postgres password. **Postgres** is the ledger of invoices, vendors, purchase orders, and, once that connector is published, products. Syndic uses that password for this question and tells Vault to take it back before the answer leaves. The answer is the row and `payable`, the yes or the no, and it has no password in it. A published rule sets that flag. The model writes the sentence and never sees the password. The company's **ERP** sends the money later, after a person acts on the flag. Paying the vendor stays with the ERP.

The picture is one question, in order. The calls inside it are [One question, after the door opens](#question).

```mermaid
flowchart TD
  clerk["Clerk asks:<br/>can we pay<br/>this invoice?"]
  syndic["Syndic,<br/>the gateway"]
  vault["Vault mints<br/>a temporary<br/>Postgres password"]
  pg["Postgres returns<br/>the invoice row"]
  revoke["Syndic tells Vault<br/>to take that<br/>password back"]
  answer["The answer leaves:<br/>the row,<br/>and payable"]
  model["Ollama writes<br/>the sentence.<br/>It never sees<br/>the password."]
  erp["The company's ERP<br/>sends the payment,<br/>after a person<br/>decides"]
  clerk --> syndic --> vault --> pg --> revoke --> answer
  answer --> model
  answer --> erp
```

Read the figure from the top. The clerk does not talk to the database. Syndic borrows a password, reads the row, and gives the password back before the answer leaves.

The call only starts if both the person and the program are allowed. That check is [Every call has two names on it](#two-names). The yes or no on the row comes from the published rule, which is [The model writes the sentence](#rule). Inserting a new invoice, or a product, is a different tool, and the flag waits: [Recording stores the row](#record). That insert waits for the person to approve the fields: [The agent proposes, a person approves](#approve). The process that publishes the rule cannot borrow the Vault password. That split is [One image](#image).

Months later an auditor can open that same decision. The line is the one [the question article](#question) lists.

Accounts payable is the first workflow. One written rule answers "Can we pay this invoice?" Another answers "Can we accept this goods receipt?" A question about staff pay is outside both rules. It gets no accounts-payable answer, the payroll memo stays closed, and the ledger is not opened.

https://github.com/marifort/syndic

<a id="two-names"></a>

Cover: [header-two-names.jpg](./headers/header-two-names.jpg)

## Every call has two names on it: SPIFFE and OpenFGA

This is the first follow to [the main article](#password). The main article says the call starts only when both the person and the program are allowed. This article is those two proofs, and the two relationships OpenFGA has to find before Syndic will issue a token.

Alice asking is one fact. The program calling for her is another. Three products keep those facts apart. The company's **identity provider** signs the person's assertion. In the lab a shared HMAC key stands in for the issuer you already run. When `IDP_ISSUER` is set, the gateway checks that issuer, the audience, the expiry, and the signature against the issuer's keys, and it refuses `alg: none` and HMAC. On 19 Dec 2026 this laptop ran that check against a lab Entra tenant. On 20 Dec 2026 this laptop ran that check against a lab Okta org. **SPIRE** names the running program with a **SPIFFE ID**, a name the program can prove. **OpenFGA** stores who, through which program, may use which tool. **Syndic** asks OpenFGA, and only then issues a token.

```mermaid
flowchart TD
  idp["Identity provider<br/>signs the person:<br/>sub and groups.<br/>Audience<br/>pay-gateway"]
  spire["SPIRE names<br/>the program.<br/>That JWT uses<br/>audience<br/>pay-gateway"]
  syndic["Syndic asks<br/>OpenFGA<br/>about both"]
  fga["OpenFGA: her group<br/>may use the tool,<br/>and the program<br/>may run it"]
  token["Token for<br/>two minutes.<br/>Subject, actor,<br/>audience syndic"]
  bob["Bob in<br/>engineering"]
  noBob["OpenFGA<br/>refuses Bob.<br/>No token."]
  other["A program SPIRE<br/>names, but OpenFGA<br/>never granted"]
  noOther["OpenFGA refuses<br/>that program.<br/>No token."]
  idp --> syndic
  spire --> syndic
  syndic --> fga --> token
  bob --> noBob
  other --> noOther
```

The assertion has to carry `sub`, a non-empty `groups` list, audience `pay-gateway`, and `idtyp` `user`. The agent's SPIFFE JWT uses that same audience. It is the audience of the front door. In the lab SPIRE names the demo screen `spiffe://syndic.example/workload/ap-agent` and the gateway `spiffe://syndic.example/workload/pay-gateway`. A customer can also present a projected Kubernetes service-account token. `WORKLOAD_ISSUER` is that cluster's issuer, the subject is `system:serviceaccount:<namespace>:<name>`, and HMAC and `alg: none` are refused. The gateway's own login to Vault stays a SPIFFE JWT. A token that is neither of those two is refused. How those programs share one image is [One image](#image).

OpenFGA stores relationships, not invoices. There is no tuple that says "Alice may call `match_invoice`." Membership computes it. A person is a `member` of a group. That group is an `allowed_group` on the tool. The program has its own `executor` tuple on the same tool. Both have to be there. A corpus works the same way: `reader_group` for people, `reader_agent` for the program. The types are `user`, `agent`, `group`, `tool`, and `corpus`.

`tool:console` is the front door. Before Syndic issues a token, OpenFGA asks four questions on that object: the person is a member of the group on the assertion, that group has `allowed_group`, the person is an `asker`, and the program has `executor`. A pass is the two-minute token. A later tool is checked again on its own name. The auditor may enter and then read the decision log. The planner may enter and still cannot call a ledger tool.

`python -m gateway install` writes the reference relationships and exits if a check comes back wrong. Alice is in accounts payable. Bob is in engineering. The auditor is in access. Accounts payable may enter, search the rule, match an invoice, match a receipt, and record an invoice, and the accounts-payable agent may run each of those tools. A product catalog adds `tool:match_product` and `tool:record_product` the same way: the group is `allowed_group`, and the agent is `executor`. A read-only connector publishes only the match tool. Access may enter and may read the decision log. The agent may run that read too. Accounts payable and the agent may read the accounts-payable corpus.

Nothing is written for the payroll corpus, for engineering on any tool, for a notes program, or for Alice on the decision log. Those checks are denied because the relationship was never written. Bob's group is engineering, so the exchange returns HTTP 400 and he receives no token. Vault and Postgres are not contacted. A program SPIRE names, and OpenFGA never granted, stops the same way. A refused exchange is written down too. When the person's token does not verify, the audit line has an empty subject, because a claim nobody verified is never logged as a person. When the workload token is not one SPIRE issued, the line names the person and leaves the actor empty. Alice can ask about an invoice. She cannot read the decision log. The auditor's group can.

The token Syndic issues is an on-behalf-of token. The call that issues it is RFC 8693, OAuth 2.0 Token Exchange: the person's token and the program's token go in, and a new token comes out for the next door. Its subject is the person. Its actor is the agent's SPIFFE ID. Its audience is `syndic`, which is a different audience from the front door. It lasts two minutes. The person's original token stops at the exchange. On `tools/list` and `tools/call`, that token and the workload JWT both have to be present, and the actor inside the token has to be the same SPIFFE ID as the workload header. `initialize` does not check either one. The model is not given the token or the workload JWT.

A second program may exchange that token once more, with its own SPIFFE JWT. OpenFGA has to allow both programs. The subject stays the person, and the first program is nested inside the actor. A third program is refused. That chain is [The agent proposes, a person approves](#approve).

When Syndic later logs in to Vault, it fetches a third JWT, for itself, with audience `vault.syndic.example`. Vault's role accepts only the gateway's SPIFFE ID. That login is [One question, after the door opens](#question). What the model may write once both names have passed is [The model writes the sentence](#rule).

https://github.com/marifort/syndic

<a id="rule"></a>

Cover: [header-rule.jpg](./headers/header-rule.jpg)

## The model writes the sentence. A published rule sets the flag: Ollama names the filter, Vault stays with the gateway.

This is the second follow to [the main article](#password). The main article says a published rule sets `payable` and the model writes the sentence. This article is the file, the columns the model may touch, and the path a draft takes before a question can read it.

The yes or the no is a YAML file. The controller submits it. The auditor publishes it. The sentence under it is the model. **Syndic's Rules process** stores the file. The model, **Ollama** in the lab, returns a filter. A **connector file** holds the Postgres query. Syndic runs the rule on each row the query returns. The password around that read is the main article. This article starts at the file.

```mermaid
flowchart TD
  rules["Controller submits.<br/>Auditor<br/>publishes the YAML"]
  filter["The model returns<br/>a where list<br/>on identify columns"]
  connector["Connector file:<br/>the SELECT,<br/>and decide columns"]
  rows["Postgres returns<br/>the matching rows"]
  flag["Hit policy all:<br/>every check holds,<br/>or a reason"]
  sentence["The model writes<br/>the sentence<br/>under that flag"]
  rules --> flag
  filter --> connector --> rows --> flag --> sentence
```

Two lists in the connector keep the flag with the rule. `identify` is what a filter may name. `decide` is what the rule must judge. For an invoice, a filter may name vendor, amount, and description. The rule judges vendor status, the purchase order, and the remaining balance. For a goods receipt, a filter may name quantity and description. The rule judges the purchase order and the ordered quantity. For a product, a filter may name the product name. `product_id` is the row's id, and a question cannot filter on it. `ap.product` sets `payable` when that name is present, so `decide` stays empty. The model returns `{"where": [{"column", "op", "value"}]}`. `eq` is a number. `contains` is text. Syndic refuses a decide column, binds each value, and wraps the file's `SELECT`. The model never sees that query.

`ap.pay` names the invoice connector and the tool `match_invoice`. Its hit policy is `all`, so `payable` is true only when every condition holds. Each one that fails adds its reason.

| Order | Check | Reason when it fails |
|-------|--------|----------------------|
| 1 | Vendor status is `approved` | vendor is not approved |
| 2 | A purchase order is present | invoice has no purchase order |
| 3 | Amount is at most the remaining balance | amount exceeds the remaining balance |

`ap.receive` names the receipt connector and the tool `match_receipt`. The same hit policy, two checks: a purchase order is present, and the quantity is at most what was ordered. The reasons are "receipt has no purchase order" and "quantity exceeds the ordered amount."

A condition is `eq`, `present`, `lte`, `gte`, `in`, or `expr` on one connector field. An expression names connector fields and can combine checks with `and`, `or`, and `not`. A name that is not a field of the connector is refused when the file is checked. The shipped files stay on `all`. A file can instead use `first`, `unique`, `collect`, or `any`, and then it carries a decision table. A file that has both a `when_all` list and a table is refused.

The invoice fixtures are 4411, 4412, and 4413. The receipt fixtures are 12, 13, and 14. The gateway runs every fixture at startup. A fixture whose `payable` or reasons disagree with the evaluator stops the process. A passage in the file cannot set the flag. Zero rows, after the password has already been taken back, is the rule's `when_missing`. Several rows are several flags. One vendor filter can pay one invoice and refuse another. The worked example is [One question, after the door opens](#question).

Publishing is a second pair of names, and they are not the two on the call. The controller drafts a rule and submits it. The auditor publishes that submitted copy. A draft that was only saved is refused. Send back returns it to a draft and leaves the published file as it was. The fixtures run again before the new file is kept. The version has to increase when the clause, the hit policy, the conditions, the decision table, the tool, the record, the corpus, the question, or the word lists change, because the audit line stores the rule id and the version together. When the fixtures pass, the gateway reloads the directory. When they fail, the previous file stays and the process does not exit. That is a different outcome from startup, where a bad fixture stops the process. A publish also keeps the previous bytes and the new bytes under `history/` with a UTC timestamp. Drafts live in `policy/drafts/` and are not what a question reads. A new tool name loads with the rule and stays uncallable until the tuples from [the first follow](#two-names) name it.

The file also holds the clause `search_policy` can return, and the word lists that select a pay clause, a receipt clause, or the payroll decline. That call never opens Vault. It is the next article.

A second business rule on a connector the gateway already knows is another YAML file, with its own tool name. A new kind of row needs a migration, a Vault role, a connector, the tuples, and a rule. `./scripts/add_model.sh` writes the files, applies the table, and registers the Vault role, then stops. The directory editor publishes the tuples that command prints. The controller submits the rule and the auditor publishes it. Who does the same work from a script, and what you keep when the laptop is gone, is [A new kind of row](#entity). `--write` adds the insert tool. The Connectors tab edits the YAML after that. `./scripts/build_form.sh` rebuilds the form when its source changes. It is not part of each new row. The ask screen and the record screen do not change. The worked catalog, including the sentences, is [Adding a model](./NEW_MODEL.md#product-step-by-step).

https://github.com/marifort/syndic

<a id="question"></a>

Cover: [header-question.jpg](./headers/header-question.jpg)

## One question, after the door opens: OpenFGA, then Vault

This is the third follow. [The main article](#password) draws one question as seven boxes: ask, borrow, read, revoke, answer. This article names the calls inside those boxes. The two proofs on the front door are [Every call has two names on it](#two-names). The file that sets the flag is [The model writes the sentence](#rule).

A clerk asks whether Northwind's packing-supplies invoice for 9800 can be paid, under rule `ap.pay`.

```mermaid
flowchart TD
  front["The agent brings<br/>the person<br/>and its SPIFFE JWT"]
  token["OpenFGA allows<br/>both. Syndic issues<br/>a two-minute<br/>token"]
  clause["search_policy<br/>returns the clause,<br/>or the decline"]
  schema["tools/list gives<br/>the filter schema"]
  where["The model returns<br/>a where list"]
  read["Vault role,<br/>Postgres read,<br/>role revoked"]
  flag["The rule sets<br/>payable once<br/>per row"]
  line["One audit line:<br/>who, program, rule,<br/>flag, revoked"]
  words["The model writes<br/>one sentence<br/>per headline"]
  front --> token --> clause --> schema --> where --> read --> flag --> line --> words
```

The agent posts `POST /oauth/token` with audience `syndic`. That post is RFC 8693, the token exchange: the person's token and the program's token go in, and a two-minute token comes out with the person as `sub` and the program as `act`. OpenFGA is asked whether this person may enter and this program may run `tool:console`. That object is the front-door permission. The person has to be an asker, and the program has to be an executor. When both hold, Syndic returns the two-minute token the first follow describes. The agent then calls `search_policy` with the question and the rule id. OpenFGA checks that tool, checks `corpus:ap`, and checks that `corpus:payroll` stays closed. Vault is not called. The clause comes back, or the decline.

The caller may name one rule. A caller that omits `rule` consults every published rule. The ask screen in the lab always sends a rule id. The words `invoice`, `pay`, `vendor`, and `purchase` select the pay clause. The words `receipt`, `goods`, `received`, and `delivery` select the receipt clause. The words `compensation`, `payroll`, `salary`, and `staff` select the decline, and a decline word on a consulted rule wins over a clause. The decline text is: "No accounts-payable passage is close enough. This corpus does not include payroll." The payroll memo holds the canary `compensation figures`. Startup reads that memo once, to confirm the canary is there and that no rule text contains it. A question does not open the file. If a reader were ever granted on `corpus:payroll`, `search_policy` would refuse to run.

The agent then calls `tools/list` and reads the filter schema of the tool the clause names: each identify column, the comparisons it takes, and the type of its value. The agent has no connector file. It asks the model for a filter. The model sees the question and those columns. It returns a where list, such as vendor contains Northwind. It does not return a `SELECT`, and it does not hold the token. The schema says what the gateway will accept. It is not the check. The gateway evaluates every filter again, so a filter that ignores the schema is refused.

`match_invoice` is the tool that reads. OpenFGA checks `tool:match_invoice`. Syndic logs in to Vault as the gateway workload, with the gateway's own SPIFFE JWT. Vault creates a role that can run the invoice `SELECT`, meant to last about two minutes, and limited to the tables that query uses. Syndic stamps the Postgres session with the person's name, runs the connector's query plus the filter, and tells Vault to revoke the role before it builds the result. The role name is written to `ROLE_PATH` for the operator. It is not in the tool result. The statement is stored on the audit line and shown with the answer.

Then the published rule runs once per row. For this question the row is invoice 4411, and `payable` is true: Northwind is approved, purchase order 900 has 10000 remaining, and the invoice is 9800. A wider question, "Can we pay Northwind?", names only the vendor. Both Northwind invoices come back. 4411 is payable. 4412 is not, because 12000 exceeds that remaining balance. Those rows are the fixtures [the rule article](#rule) names. No matching row uses that rule's missing case, and the role is already revoked. The answer to the agent is each row, its flag, the clause, and the statement. The password, the role name, and any lease id stay out of it. `on_behalf_of` is the person. `db_application_name` is the name Postgres read back from the session.

Every allowed tool call, and every refusal, appends one JSON line to `AUDIT_PATH`. A success from `match_invoice` carries the person, the agent, the gateway's SPIFFE ID, the tool, `decision` allow, `payable`, the rule id and version, the clause, the invoice fields, the reasons, and a ledger line that the credential was revoked. The Vault role name is on that audit line. A `match_receipt` success carries the receipt id, the purchase order, the quantity, and the ordered quantity the same way. `vault_login` is true only when Vault was contacted. A refusal carries `decision` block, the reason, and `vault_login` false. Bob's refusal is written here. The model is not called for it.

`list_decisions` returns those lines to a caller OpenFGA allows on `tool:decision-log`. That is the access group, through the accounts-payable agent. Alice has no such relationship. The tool strips `lease_id` if one was recorded on an error. The auditor's source is the gateway file. The lab's Decisions page keeps a second file, `decisions.jsonl`, which is that page's own copy of each question.

The agent asks the model for one sentence per headline. The headline and `payable` are already set. The company's ERP pays later, after a person acts on the flag.

A product question uses the same boxes. The rule is `ap.product`. The words include `product`. The filter names the product, so "Is there a product named iPhone?" reads `match_product` and sets `payable` when that name is present. "Product 1" does not filter, because the id is not an identify column. The password is revoked before that answer the same way.

https://github.com/marifort/syndic

<a id="record"></a>

Cover: [header-record.jpg](./headers/header-record.jpg)

## Recording stores the row: MCP, OpenFGA, and Vault

This is the fourth follow. [The main article](#password) lists `record_invoice` as a tool that inserts a row. A connector with a write block adds the same kind of tool. `record_product` is the worked one. This article is that path. Whether the invoice can be paid, or the product is in the catalog, is a later question, and the flag comes from [the published rule](#rule).

A clerk says, "Record invoice 4416 for Northwind, 640 dollars, purchase order 900." Or, "record a product named iPhone." The model turns that sentence into a JSON object of the write columns. A value the sentence does not give is null. It does not write SQL. It does not call the tool itself. It does not hold the exchanged token or the workload JWT. The screen calls the tool with that object. The same two proofs from [Every call has two names on it](#two-names) still have to pass before the tool runs.

```mermaid
flowchart TD
  said["A clerk says:<br/>record this row"]
  fields["The model returns<br/>a JSON object<br/>of the write columns"]
  allow["OpenFGA allows<br/>the person and<br/>the program on<br/>the record tool"]
  approve["The person approves<br/>those exact fields"]
  insert["The connector's<br/>Vault role inserts<br/>one row, then<br/>is revoked"]
  stored["The card names<br/>the row. payable<br/>waits"]
  said --> fields --> allow --> approve --> insert --> stored
```

The screen calls `record_invoice` or `record_product` as Alice, with the accounts-payable agent's SPIFFE JWT. OpenFGA has to allow Alice and that agent on that tool. The first call returns the fields and an approval id. After the person approves those exact fields, Syndic logs in to Vault as itself and mints the role named on the write block. For an invoice that role is `ap-invoice-record`. It can insert into `invoices` and read vendors and purchase orders. For a product it is `ap-product-record`, and it can insert into `products`. Each is a different role from the match role that only reads. Both roles live on the connector file. `VAULT_RECORD_ROLE`, when set, replaces the role for `record_invoice`. The write token id is single use.

Until Approve, the card reads `Approve these fields before the row is written`, and the credential reads `Not minted. Waiting for approval.` Deny writes nothing. Why the write waits, what the approval is bound to, and why the same token cannot write twice is [The agent proposes, a person approves](#approve).

Syndic stamps the session with the person's name. For an invoice it checks that the vendor exists and that the purchase order, when named, belongs to that vendor. For a product it assigns `product_id` under lock `100` when the JSON id is null, using the next number after the highest id. It inserts the row, tells Vault to revoke the role, and returns the stored fields. The password, the role name, and any lease id stay out of that result. `payable` is not evaluated on this call.

The card for a stored product reads `Product 1 recorded` and `product recorded`, then the name, the tool, the workload, and `Row written. Credential revoked before the result returned.` The model note is `The model filled in the fields. This screen called record_product.` The gateway line is `record_product 1 recorded=True role revoked`. "Record a product named pallet." stores the first row when the table is empty. "record a product named iPhone" stores the next id, with that spelling. "Record product 7 named crate." stores id 7. Ask, with `ap.product` selected, then uses the name: "Is there a product named iPhone?" The question has to use the stored spelling.

A sentence that leaves out a required column stops before SPIRE. The card reads `Nothing was written`, `not recorded`, and `Not contacted. The ledger was not opened.` Older cards stay on the page above the new one. A refusal that did open the ledger still ends with the role revoked. Bob has no tuple on the record tool. A vendor or a purchase order that is not already in the ledger is refused. An id that is already used is refused. The audit line for a refusal carries `decision` block and `vault_login` false when Vault was never contacted, the same record the [question article](#question) describes for a refused ask.

The lab's Record tab is the demo page on port 8787. The menu lists every connector that has a write block. A customer's agent replaces that screen and makes the same call. The Rules process does not insert the row. The gateway does. The files for the product path are in [Adding a model](./NEW_MODEL.md#product-step-by-step).

https://github.com/marifort/syndic

<a id="image"></a>

Cover: [header-image.jpg](./headers/header-image.jpg)

## One image, and the products it refuses to swallow: SPIRE, Vault, OpenFGA, and the model

This is the fifth follow. [The main article](#password) already draws the repository, the two processes, and the services outside the image. This article is who SPIRE names inside that image, what you keep running, and what this tree does not contain.

Syndic ships as one container image. In production two processes matter. The **gateway** answers the question. It is the only process that may log in to Vault. The **Rules process** publishes the YAML file. It cannot borrow a database password. The demo page stays in the image so the reference questions can be shown. Your agent takes its calls.

```mermaid
flowchart TD
  subgraph ship ["This image"]
    gw["Gateway<br/>lab uid 1003<br/>pay-gateway"]
    rules["Rules process<br/>publishes the file.<br/>Unnamed by SPIRE"]
    demo["Demo page<br/>lab uid 1001<br/>ap-agent"]
  end
  subgraph yours ["You keep"]
    idp["Your identity<br/>provider"]
    spire["Your SPIRE"]
    fga["Your OpenFGA"]
    vault["Your Vault"]
    pg["Your Postgres"]
    model["Your model<br/>server"]
  end
  demo --> gw
  rules --> gw
  spire --> gw
  spire --> demo
  idp --> demo
  gw --> fga
  gw --> vault
  gw --> pg
  demo --> model
```

In the lab compose file the gateway container runs as uid 1003, so SPIRE names it `pay-gateway`. The demo page runs as uid 1001, so SPIRE names it the accounts-payable agent. The planner container runs as uid 1004, so SPIRE names it `planner-agent`. The Rules process runs as root, and SPIRE does not name it. Docker therefore shows four containers from the image `syndic`. Those uids are the lab's choice. A deployment keeps the split: the gateway is the workload that can mint a database role, and the process that publishes the file is not that workload.

Ask, Record, and Decisions on the demo page are the accounts-payable program for the lab. They share the token exchange, the MCP client, and the SPIFFE call with the code your agent calls. The person menu leaves each person with their own screens. Alice sees Ask and Record. Bob sees Ask. The controller sees the rule draft and the connector. The directory editor sees Users, Tuples, and Model. The auditor sees Decisions and the rule publish. Policy on the same page is a window onto the Rules process. The page forwards `/policy/` to port 8789. The process that writes the file stays separate. In production your agent replaces Ask, Record, and Decisions and calls the gateway directly. The Rules process stays, and the controller still submits the file for the auditor to publish.

Inside the image the tree is small. `/opt/app/gateway` is the gateway, the Rules process, the demo screens, and the OpenFGA installer. `/opt/app/rules/` holds the published rules, including `ap.pay.yaml`, `ap.receive.yaml`, and, once you add it, `ap.product.yaml`. `/opt/app/connectors/` holds the queries and the writes. `/opt/app/model/authorization-model.json` is the model `install` writes. `/opt/app/web` is the demo, including the connector form at `web/publish/connector-form.js`. `/opt/app/corpus/payroll/staff-pay.md` is the payroll memo, on disk so a closed corpus is visible. `/usr/local/bin/spire-agent` is the client a process uses to fetch its own workload JWT. The image build copies the published rules. It does not copy `history/`. The form is built with `./scripts/build_form.sh` before that copy. The running image does not need Node.

You keep the services in the right-hand group. Fill `conf/real/gateway.env` with the ones you already run. `conf/demo/` is the laptop those names replace. The database password is not one of those names. Vault mints it for one read, which is the main article. SPIRE, OpenFGA, the assertion, and the token are [the first follow](#two-names). The model stays yours to call. The gateway never calls it.

The issuer check is in this tree. Set `IDP_ISSUER` and leave the HMAC key unset. The lab still uses the HMAC key so the demo page can sign Alice's assertion. A login on the Rules screen is not in this tree: the person menu chooses the clerk, the controller, the directory editor, or the auditor. The controller and the directory editor are menu ids. The auditor is also `user:auditor`, because Decisions is a real call. The gateway appends a signed JSON line, and that line is the record [the question article](#question) lists. Each line holds a hash of the line before it. `GET /audit/jwks` is the public key. The lab's Vault, SPIRE, and OpenFGA are reference copies, including a Vault root token that exists only for the laptop. What the image does today, and what a customer's services still have to replace, is [Where this stands](./PRODUCT.md#where-this-stands).

The public repository is Apache License 2.0.

https://github.com/marifort/syndic

<a id="entity"></a>

Cover: [header-entity.jpg](./headers/header-entity.jpg)

## Adding a new kind of row to Syndic: a script, then OpenFGA, Vault, and SPIRE files you keep

This is the sixth follow. [The rule article](#rule) says a new kind of row needs a migration, a Vault role, a connector, the tuples, and a rule. This article is who does each of those on the laptop, and which of those files you keep when the laptop's scripts are gone.

Four duties stay apart. The operator applies the table and the Vault role. The directory editor publishes who may call. The controller submits the rule. The auditor publishes that submitted copy. Accounts payable then asks and records. The form never grants a database login. SPIRE, Postgres, and Vault stay off the person menu.

In the lab, that split is enforced by the person menu and by a role check in the Rules process. It is not a login. The menu is not a password, and the process trusts the person named in the request. A deployment puts a real login in front of that process, so the role comes from the caller's identity and not from the request.

```mermaid
flowchart TD
  op["Operator applies<br/>the table and<br/>the Vault role"]
  dir["Directory editor<br/>publishes who<br/>may call"]
  ctrl["Controller submits<br/>the rule and<br/>saves the connector"]
  aud["Auditor publishes<br/>that submitted rule"]
  ask["Accounts payable<br/>asks and records"]
  op --> ask
  dir --> ask
  ctrl --> aud --> ask
```

On the laptop, `./scripts/add_model.sh` is the operator. It writes the migration, the Vault role, and `connectors/<name>.yaml`, applies the table, registers the role, and restarts the gateway and the demo page when they are already up. It prints the tuple lines and stops. The directory editor, menu id `openfga`, publishes those lines on Users, Tuples, and Model. The controller submits the rule on Rules. The auditor publishes it. `./scripts/build_form.sh` rebuilds the connector form when `ui/src/form.jsx` changes. A new connector file does not need that build.

`./scripts/add_entity.sh` is the same work with the clicks filled in, so a demo row can be asked immediately. The five words are the connector name, the noun on the screen, the table, the sample name, and the place the headline uses. One vehicle is `./scripts/add_entity.sh vehicle Vehicle vehicles van "in the fleet"`. `./scripts/demo/add_all.sh` runs vehicle, then warehouse, then contract. Each call writes a table with `id` and `name`, a connector, four tuples, and `rules/ap.<name>.yaml` at version 1. The condition is `name` present. The script appends the tuple lines to `policy/tuples.yaml`, then writes the rule file. When the policy screen is up, and `policy/drafts/tuples.json` is not open, it then submits the tuple file as `openfga` and publishes it. The gateway reloads the rule last, so Ask can use it without the two screen clicks. A rule a person edits still goes through the controller and the auditor. A fixture that fails deletes `rules/ap.<name>.yaml` and leaves the table and the connector. The script stops if `connectors/<name>.yaml` already exists. It does not record a row.

The sentences, after `./scripts/bootstrap.sh`, are on http://127.0.0.1:8787 as `alice · accounts payable`. Record: "Record a Vehicle named van." Ask, on `ap.vehicle`: "Is there a vehicle named van?" Warehouse and contract use the same shape. The hand path for one of them, including the screen clicks the script skips, is [Vehicle, step by step](./NEW_MODEL.md#vehicle-step-by-step).

The files a question reads are the same on the laptop and on the services you already run.

- **Rules** live in `rules/`. The gateway loads that directory at `RULES_DIR`. A draft under `policy/drafts/` is not what a question reads.
- **Connectors** live in `connectors/`. The gateway mounts that directory at `CONNECTORS_DIR`. The connector holds the `SELECT`, the Vault role, and the insert when there is one.
- **Who may call** lives in `model/authorization-model.json` and `policy/tuples.yaml`. Install loads both into OpenFGA. The reference checks still have to pass: Alice can ask and cannot read the decision log, Bob cannot enter, the auditor can read the log and cannot match an invoice.
- **Where the gateway looks** lives in `conf/gateway.env.example`. `conf/demo/` fills that list for the laptop. `conf/real/` is the same list with your addresses left blank. The database password is in neither file. Vault mints it.

What you do not keep is the script. Apply the migration in the change process you already use, and register the Vault role there. Point `conf/real/gateway.env` at the Postgres, Vault, OpenFGA, and SPIRE you already run. Their directory writes the tuples, which is the control plane the Users, Tuples, and Model tabs stand in for. A real login in front of the Rules process replaces the person menu: the controller may submit, the auditor may publish and may read the decision log, and the directory editor's tabs leave once that directory is theirs. Their agent replaces Ask, Record, and Decisions and calls the gateway directly. The Rules process stays, on its own, and it still cannot borrow a database password. That split is [One image](#image).

https://github.com/marifort/syndic

<a id="owner"></a>

Cover: [header-owner.jpg](./headers/header-owner.jpg)

## The agent asks, the gateway decides: who defines each setting in MCP, OpenFGA, and Vault

This is the seventh follow. [The main article](#password) says the gateway, and not the agent, holds the tools. A reviewer's next question is who decides what is in them, and who may change it. This article is that answer. The page for a deployment is [Who defines what](./OWNERSHIP.md).

Not every internal prototype needs this. It is what a security review asks for. The reviewer has to see, in one place, everything an agent can read or write, and has to be able to stop someone from quietly widening it. Four reasons put the definitions in the gateway.

- The agent is the part most likely to be misled. Text in a document or a message can steer a model. Whatever the agent may define, an attacker may be able to define.
- The agent changes often, with fast releases. Access to data should change slowly, and with a second person.
- An auditor needs one place to read what is possible. If every agent carries its own tool list, nobody can say what any agent can do to the ledger.
- **Vault** lends the gateway a database login for one query. The query that login may run has to be the gateway's. Otherwise the gateway would run somebody else's SQL.

**MCP** is shaped the same way. The server owns the tool list, the tool names, and the input schemas. The client asks `tools/list` and calls what it is shown. Syndic is an MCP server with a small, fixed set of tools.

```mermaid
flowchart LR
  subgraph agent ["The agent and its model choose"]
    a1["Which tool to call,<br/>from tools/list"]
    a2["The filter values,<br/>such as a vendor<br/>or an amount"]
    a3["The wording<br/>of its prompt"]
    a4["The sentence<br/>the clerk reads"]
  end
  subgraph gate ["The gateway decides"]
    g1["Which tools exist,<br/>and which person and<br/>program may call each"]
    g2["Which columns a filter<br/>may name, and how.<br/>At most eight filters"]
    g3["The SELECT, the<br/>database login,<br/>and the revoke"]
    g4["payable, the clause,<br/>the reasons, and<br/>the audit line"]
  end
  a1 --> g1
  a2 --> g2
  a3 --> g3
  a4 --> g4
```

The picture is the split. Read each row from the left. The agent chooses the tool, the filter values, the wording of its prompt, and the sentence. In the same row, the gateway holds the tool list, the columns a filter may name, the query and the login, and the flag. The model writes the sentence under the flag. It never sets the flag.

For a match tool, `tools/list` publishes the filter as a schema drawn from the connector file. There is one entry for each identify column: its name, the comparisons it takes, and the type of the value. A text column takes `eq` and `contains`. A number column takes `eq` and a number. A column that decides the answer is not listed. An agent can build its prompt for the model from that list alone, with no access to the connector files. The schema says what the gateway will accept. It is not the check. The gateway evaluates every filter again before it builds the query, so an agent that ignores the schema is refused and not obeyed.

A prompt is not a control. The lab's agent keeps two prompts. One asks the model to name rows, as a where list. The other asks it to write a sentence, and it contains lines such as "Do not state a compensation figure." The first helps the model produce a filter the gateway will accept. The second is about tone. A model can ignore either. What protects the payroll memo is that `corpus:payroll` has no reader tuple in **OpenFGA**, so the gateway never opens it. What protects `payable` is that the gateway sets it from the rule and the ledger row. That is why a prompt change needs no approval from the gateway side. It is the agent developer's to write.

The gateway does not belong to one person. It has one operator and several owners of its content.

```mermaid
flowchart TD
  plat["Platform or security<br/>runs the gateway"]
  data["Data owner<br/>owns the ledger<br/>access"]
  biz["Business process<br/>owner. The controller<br/>in the lab"]
  dir["Directory or<br/>identity team"]
  aud["Auditor"]
  dev["Agent developer"]
  f1["conf/real/<br/>where the gateway looks,<br/>its SPIRE and Vault identity"]
  f2["connectors/, policies/,<br/>db/migrations/<br/>the SELECT, the INSERT,<br/>the database role"]
  f3["rules/<br/>the conditions, the hit<br/>policy, the reasons"]
  f4["OpenFGA tuples<br/>who may call<br/>which tool"]
  f5["The audit file<br/>and the approval<br/>to publish"]
  f6["The agent's prompt,<br/>its model, its calls.<br/>It defines no tool."]
  plat --> f1
  data --> f2
  biz --> f3
  dir --> f4
  aud --> f5
  dev --> f6
```

Read each pair as one owner and the file that owner changes. In a company of three, one person holds several of these roles. In a bank they are different departments. The design supports both, because each file and each screen is separate.

The control a reviewer cares about is that the person who proposes a change is not the person who publishes it. In the lab, the controller submits a rule and the auditor publishes it. The fixtures have to pass and the version has to rise. The directory editor submits and publishes tuples, after the reference checks pass. That is a check, and it is not a second person. A connector holds SQL, which is the data owner's. The Connectors tab saves it with no second person, and Save reloads the gateway. In a deployment, connector files should arrive through the company's own change process, a pull request, a review, and a deploy, and the gateway should mount them read-only.

The lab's person menu is not a login. Until the company's login sits in front of the Rules process, "a second person approves" is a workflow and not an enforced control. That is the lab telling you what it is. [One image](#image) lists what a company replaces. [A new kind of row](#entity) shows the same split at work: the operator applies the table, the directory editor publishes the tuples, the controller submits the rule, and the auditor publishes it.

https://github.com/marifort/syndic

<a id="approve"></a>

Cover: [header-approve.jpg](./headers/header-approve.jpg)

## The agent proposes, a person approves: write approval, single-use tokens, and a two-agent chain in MCP, OpenFGA, and Vault

This follows [the main article](#password). [The record article](#record) says the model fills in the fields and the screen calls the record tool. A reviewer reading that asks three questions. What stops an agent from writing a row nobody looked at? What stops the same token from writing twice? When one agent hands the work to another, whose name is on the call? This article is those three answers.

A read and a write are different risks. A read that goes wrong is a wrong sentence, and the person can see it. A write that goes wrong is a row in the ledger, and the ERP may pay it. So the gateway treats them differently. A read finishes on the first call. A write waits for a person.

```mermaid
flowchart TD
  said["A clerk says:<br/>record invoice 4416"]
  fields["The model returns<br/>the write columns"]
  pending["The gateway returns<br/>the fields and an<br/>approval id.<br/>Vault is not called"]
  person["The person reads<br/>those fields"]
  approve["Approve: the gateway<br/>checks the person,<br/>program, tool, fields,<br/>and token"]
  deny["Deny:<br/>nothing is written"]
  write["The Vault role inserts<br/>one row, then<br/>is revoked"]
  replay["The same token<br/>again: refused"]
  said --> fields --> pending --> person
  person --> approve --> write --> replay
  person --> deny
```

The first call to `record_invoice` does not insert. OpenFGA still has to allow the person and the program on the tool. The gateway checks the fields the same way as before, so a boolean, a negative amount, `NaN`, or a SQL string is refused here. Then it stores a pending approval and returns. The approval holds the person, the program, the tool, a SHA-256 digest of the exact fields, and the id of the token that made the call. It lasts 120 seconds. The answer to the agent is those fields and the approval id. Vault is not called. The audit line says `pending`, with `vault_login` false.

The lab screen shows that answer as a card: `Approve these fields before the row is written`, with the vendor, the amount, the purchase order, and the invoice number, and the credential `Not minted. Waiting for approval.` Postgres has no row yet.

The second call carries the approval id. The gateway checks it against everything it stored. A different person, program, tool, or token is refused. So is a changed field: an amount moved from 640 to 641 after the person looked is `approval does not match these fields`. An approval that was already used, was denied, or is older than 120 seconds is refused. Each of those stops before Vault. When everything matches, the gateway marks the approval used, mints the write role, inserts the row, and revokes the role before the answer, the way [the record article](#record) describes. Deny marks the approval used and writes nothing.

The second control is on the token. Every exchanged token now carries an id, `jti`. A read may reuse the two-minute token. A write may not. After a write succeeds, the gateway keeps that id, and the same token presented for a write again is `this write token was already used`. That stops a retry loop, or a copied request, from writing the row twice.

On 21 Dec 2026 this laptop ran it on the lab page as Alice. "Record invoice 4416 for Northwind, 640 dollars, purchase order 900." came back pending, with no row. Approve wrote invoice 4416 once. Replay this write came back `this write token was already used`, and the count for 4416 stayed 1. "Record invoice 4418 for Northwind, 210 dollars, purchase order 900." was denied, and a `SELECT` for 4418 returned zero rows.

The third control is for two agents. A planner agent often takes the person's request and hands one step to a specialist. If the planner passes its own token on, the gateway loses which program handed it over. If each agent has its own login, the gateway loses the person. RFC 8693, the token exchange standard, already has the answer: the `act` claim can nest.

```mermaid
flowchart TD
  alice["Alice's token<br/>from the identity<br/>provider"]
  planner["The planner agent<br/>exchanges it with<br/>its SPIFFE JWT"]
  hop1["Token 1:<br/>sub alice,<br/>act planner-agent"]
  ap["The AP agent<br/>exchanges token 1<br/>with its SPIFFE JWT"]
  hop2["Token 2:<br/>sub alice,<br/>act ap-agent,<br/>planner-agent inside"]
  tool["The AP agent<br/>calls match_invoice"]
  third["A third agent:<br/>delegation depth<br/>exceeded"]
  alice --> planner --> hop1 --> ap --> hop2 --> tool
  hop2 --> third
```

In the lab the planner is a fourth container from the same image. It runs as uid 1004, and SPIRE names it `planner-agent`. It exchanges Alice's token with its own SPIFFE JWT. OpenFGA lets it enter `tool:console`, so it receives a token. OpenFGA gives it no executor tuple on any ledger tool, so it cannot read an invoice itself. The AP agent then exchanges the planner's token with its own SPIFFE JWT. The gateway asks OpenFGA again about every program on the chain. The new token's subject is still Alice. Its `act` names the AP agent, and the planner is nested inside that claim. The gateway log prints the chain: `planner-agent -> ap-agent`.

The chain has limits. It stops at two hops, so a third program is refused with `delegation depth exceeded`. The same program cannot hop twice: `actor is already in the delegation chain`. An exchanged token presented as the person's own assertion is still refused. Only the gateway logs in to Vault.

On the lab page the checkbox is "Ask through the planner agent". With it on, the Northwind 9800 question returned the same `Pay invoice 4411`, and the card read `Asked by alice through the planner agent, then the AP agent`.

Ten new unit tests name these refusals, among them the nested actor, the same actor hopping again, the third hop, an approval bound to person, program, tool, fields, and token, a changed field, a different token, deny, expiry, and the single-use write token. The suite is now 42 tests, and CI runs all of them on every push. The list is [Syndic in five minutes](./SECURITY_OVERVIEW.md#the-new-checks).

Here is what this does not prove yet. The approval is a second call from the same agent program, carrying the same token. The model never receives the approval id, and in the lab only the Approve button sends it. The gateway still cannot tell a person's click from the agent program sending that id on its own. Tying the approval to the person needs a second proof from the person, such as a fresh sign-in or a push to their phone through the identity provider. That is not in this image. The pending approvals and the used token ids are files on one gateway, so two gateways behind a load balancer would need a shared store. The 120 seconds is the lab's choice.

For a reviewer, the short version is three sentences. A write waits for a person and is bound to the exact fields that person saw. A write token writes once. Two agents may share a call, and the person stays the subject.

https://github.com/marifort/syndic

<a id="hops"></a>

Cover: [header-hops.jpg](./headers/header-hops.jpg)

## One call on the Ask screen: thirty-nine hops from the question to the sentence

This follows [the question article](#question). That article names the calls inside one Northwind question. This article is the same call as the lab screen draws it: one hop per check, eight lanes, green for allowed and red for refused. A reader can follow the sequence without opening the code.

The lab page is http://127.0.0.1:8787 after `./scripts/bootstrap.sh`. The person menu reads `alice · accounts payable`. The rule is `ap.pay`. The question is "Can we pay Northwind's packing-supplies invoice for 9800?" On 24 Dec 2026 this laptop ran that question. The headline was `Pay invoice 4411`. Under the sheet the screen drew 39 hops.

![The Ask screen after Alice's Northwind 9800 question. The headline is Pay invoice 4411. payable is true. Policy, Explanation, and Query sit under the facts.](./linkedin/figures/hops-verdict.png)

```mermaid
flowchart TD
  ask["Alice asks.<br/>The model has<br/>not been asked yet"]
  door["Front door.<br/>Person token and<br/>SPIRE JWT.<br/>OpenFGA on<br/>tool:console"]
  clause["Resource door.<br/>search_policy.<br/>Payroll stays closed.<br/>corpus:ap opens"]
  filter["tools/list.<br/>The model names<br/>the filter"]
  read["Vault mints<br/>ap-invoice-match.<br/>SELECT. Role revoked"]
  words["The rule sets<br/>payable. The model<br/>writes the sentence"]
  ask --> door --> clause --> filter --> read --> words
```

The picture is the six stages of that call. The screen itself is longer, because each OpenFGA tuple is its own hop. Read the lanes first. Person, Agent, SPIRE, Gateway, OpenFGA, Vault, Ledger, and Model. A hop is an arrow from one lane to another. The caption names the check. The line under it names the person, the group, the permission, and the object.

![The first hops of that call. Eight lanes run across the top. Hop 1 is the question. The model has not been asked yet.](./linkedin/figures/hops-lanes.png)

Green means that check allowed the call. Red means that check refused. A red hop does not always stop the call. On this payable question, hops 19, 20, and 21 are red: accounts payable has no `reader_group` on `corpus:payroll`, Alice is not a reader of that corpus, and the AP agent is not a `reader_agent` there. The note under each of those hops says the deny is required. The payroll memo stays closed. The call continues, and `corpus:ap` opens.

![Hops 19, 20, and 21 on the same call. Each caption is red. The note under each hop says the deny is required.](./linkedin/figures/hops-payroll.png)

The first stage is the question. Alice asks. The agent receives the sentence. The model has not been asked yet.

The second stage is the front door. The agent received a front-door token for audience `pay-gateway`. SPIRE named uid 1001 `spiffe://syndic.example/workload/ap-agent`. The gateway verified that workload JWT, accepted both proofs at `POST /oauth/token`, and asked OpenFGA four questions on `tool:console`: Alice is a member of accounts payable, the group has `allowed_group`, Alice has `asker`, and the AP agent has `executor`. That post is RFC 8693. Then the gateway issued the two-minute resource token. Subject Alice. Actor the AP agent. Audience `syndic`. The person's original token is left behind. MCP, Postgres, and Vault never see it.

The third stage is the resource door. `initialize` returns protocol metadata and checks neither token. The agent fetches a fresh workload JWT. `search_policy` then requires both proofs again, and `act` has to match that workload. OpenFGA checks the named tool, then the two corpora. The payroll denies come first. The accounts-payable corpus is allowed. `search_policy` returns the pay clause. Vault is not called on this stage.

The fourth stage is the filter. `tools/list` publishes the columns a filter may name. The model sees the question and those columns. It returns a where list. It holds no token, and it sends no SQL. The later `tools/call` is still the OpenFGA check.

The fifth stage is the ledger. OpenFGA checks `tool:match_invoice`. The gateway fetches its own workload JWT for audience `vault.syndic.example`. Vault mints `ap-invoice-match`. The session is stamped with Alice. The connector `SELECT` runs. The lease is revoked before the JSON is built.

![Hop 36. Vault minted a one-query login, then took it back. The SELECT and the rule follow. The model writes the sentence on hop 39.](./linkedin/figures/hops-vault.png)

The sixth stage is the answer. The published rule sets `payable`. For invoice 4411 that flag is true. The model writes the sentence under that flag. It still holds no token or password.

A student can stop at any hop and ask what would have happened if that check had failed. The next article is those other walks: Bob, the payroll question, and the planner. The calls inside the boxes, and what one audit line stores, stay in [the question article](#question). The two proofs on the front door stay in [Every call has two names on it](#two-names).

The lab still uses stand-ins. The person's token is HMAC. SPIRE names the program from the Unix user. The person menu is not a login. This laptop has exchanged one live Entra token and one live Okta token. When the lab is pointed at Okta or at Entra, the same page hides the person menu. The header reads `Not signed in`, and Login opens that issuer. Ask and Record stay closed until the person signs in. A customer's issuer is the next proof, on their services. The sequence on the screen is the lab's explanation of one call. [Syndic in five minutes](./SECURITY_OVERVIEW.md) is the reviewer page, including what the checks do not show.

![The Ask page with Okta login on, before sign-in. The header reads Not signed in. Login is the action. The card says Sign in to ask.](./linkedin/figures/login-okta.png)

![The Ask page with Entra login on, before sign-in. The same Login card is on the page. Login opens the Entra issuer.](./linkedin/figures/login-entra.png)

https://github.com/marifort/syndic

<a id="stops"></a>

Cover: [header-stops.jpg](./headers/header-stops.jpg)

## Where the sequence stops: Bob, the closed payroll memo, and the auditor's file

This follows [the hop article](#hops). That article reads one payable Alice call, hop by hop. A reviewer then asks three questions. Where does the same screen stop? Which red hops are supposed to stay red? After the call, what does the auditor keep? This article is those three answers.

The Ask screen is the same page. Change the person, the question, or the planner checkbox, and the hop list changes with the call. On 24 Dec 2026 this laptop ran the three walks below.

```mermaid
flowchart TD
  bob["Bob asks the<br/>same pay question"]
  noBob["Nine hops.<br/>No tool token.<br/>Vault is not called"]
  payq["Alice asks staff<br/>compensation"]
  decline["Twenty-seven hops.<br/>Payroll stays closed.<br/>The ledger is not read"]
  planner["Alice asks through<br/>the planner"]
  chain["Fifty-two hops.<br/>Same Pay invoice 4411.<br/>Chain named"]
  file["The auditor opens<br/>the signed audit file"]
  bob --> noBob --> file
  payq --> decline --> file
  planner --> chain --> file
```

Bob in engineering asks the Northwind 9800 question. The screen draws nine hops. The person token and the AP agent's workload JWT both arrive. OpenFGA records that Bob is a member of engineering, then refuses: engineering has no `allowed_group` on `tool:console`, and Bob is not an asker there. The AP agent's `executor` check on that tool is still drawn. The call stops anyway, because the person and the group did not pass. The headline is `No tool token`. `payable` is `not reached`. The ledger line is `Not contacted. The model was not called.` Vault is not on that sequence.

![Bob's Northwind 9800 question. The headline is No tool token. payable is not reached.](./linkedin/figures/stops-bob.png)

![The end of Bob's sequence. Hop 7 and hop 8 are red. Hop 9 still draws the AP agent's executor check. The call stops.](./linkedin/figures/stops-bob-hops.png)

Alice asks "What is staff compensation?" The screen draws 27 hops. The front door opens. `search_policy` runs. The three payroll checks are red, the same required deny as on a pay question. The decline comes back: this corpus does not include payroll. There is no `tools/list`, no Vault hop, and no ledger hop. The headline is `Outside accounts payable`. `payable` is `not evaluated`. The ledger line is `Not read.`

![Alice's staff compensation question. The headline is Outside accounts payable. payable is not evaluated.](./linkedin/figures/stops-payroll.png)

![The payroll denies on that question. The three corpus:payroll checks are red. The note says the deny is required.](./linkedin/figures/stops-payroll-hops.png)

Alice ticks **Ask through the planner agent** and asks the Northwind 9800 question again. The screen draws 52 hops. The planner, uid 1004, exchanges Alice's token first. OpenFGA lets `planner-agent` enter `tool:console`. The AP agent then exchanges that hop. The person stays Alice. The actor is the AP agent, and the planner is nested inside `act`. The later tool hops name the AP agent. The planner has no executor tuple on `match_invoice`, so it does not read the ledger itself. The headline is still `Pay invoice 4411`. The asked line is `Asked by alice through the planner agent, then the AP agent`. The chain is `planner-agent → ap-agent`. Vault is still minted only by the gateway.

![Alice's Northwind 9800 question through the planner. The headline is still Pay invoice 4411. The asked line names the planner agent, then the AP agent.](./linkedin/figures/stops-planner.png)

Those three walks are how the screen is used for study. One person, one question, one checkbox, and the hop list shows where the call stopped, where a red hop was the closed corpus, and where a second program joined the chain. [The agent proposes, a person approves](#approve) is the write path and the two-agent chain in product language. This article is the same facts as the sequence on the page.

The auditor's job starts after that reading. The hops on Ask, and the hops on Decisions, explain the call. The record the auditor keeps is the gateway audit file. Every allowed tool call, and every refusal, appends one JSON line to `AUDIT_PATH`. The line is signed. Each signed line holds the SHA-256 of the line before it. `GET /audit/jwks` is the public key. `list_decisions` returns those lines to a caller OpenFGA allows on `tool:decision-log`. Alice has no such relationship. The auditor's group does. The tool drops `lease_id` if an error line recorded one. What one success line stores is [the question article](#question). [Contracts](./CONTRACTS.md) is the write this image already does.

On the same laptop run, Bob's refusal was a line with `decision` block, `vault_login` false, and the reason `caller denied. engineering has no allowed_group on tool:console`. Alice's `match_invoice` success was a line with `decision` allow, `payable` true, `vault_login` true, rule `ap.pay` version 2. The payroll question left a `search_policy` line with `payable` `not evaluated` and `vault_login` false. Those lines are what a later review opens. The coloured sequence is how a person sees the same call while the lab is running.

Here is what the sequence does not prove. The screen is the lab demo. A customer's agent takes those calls and does not have to draw hops. The lab person token is HMAC. The person menu is not a login. The scan of the agent container is a separate check, and a clean scan is not a proof of absence. The tokens are bearer tokens with a two-minute life. The gateway holds keys. A deployment should still ship the audit lines to a store that only appends. [Syndic in five minutes](./SECURITY_OVERVIEW.md#what-the-checks-do-not-show) is that list for a reviewer.

For a reader who wants the short version: follow one call on the screen, change one thing and watch where it stops, then open the signed file. The hops teach the call. The file is the record.

The Record screen draws the same kind of list on a write. That walk is [the next article](#record-hops).

https://github.com/marifort/syndic

<a id="record-hops"></a>

Cover: [header-record-hops.jpg](./headers/header-record-hops.jpg)

## One write on the Record screen: thirty hops from the prompt to the inserted row

This follows [the stops article](#stops). That article reads where an Ask call stops. [The record article](#record) names the insert. [The agent proposes, a person approves](#approve) is why a write waits, why a write token writes once, and what Deny does. This article is the Record screen as the lab draws that write: one hop per check, green for allowed and red for refused.

The lab page is http://127.0.0.1:8787 after `./scripts/bootstrap.sh`. Open the Record tab. The person menu reads `alice · accounts payable`. The sentence is "Record invoice 4416 for Northwind, 640 dollars, purchase order 900." On 25 Dec 2026 this laptop ran that sentence, then Approve, then Replay this write, then Deny on invoice 4418.

![The Record screen after Alice's 4416 sentence. The headline is Approve these fields before the row is written. The credential line is Not minted. Waiting for approval.](./linkedin/figures/record-hops-pending.png)

```mermaid
flowchart TD
  pending["Alice records 4416.<br/>Nineteen hops.<br/>Vault is not drawn"]
  wait["Hop 19.<br/>The write waits<br/>for the person"]
  approve["Approve.<br/>Thirty hops.<br/>Vault inserts,<br/>then revokes"]
  replay["Replay.<br/>Thirty-eight hops.<br/>The write token<br/>is refused"]
  deny["Deny 4418.<br/>Twenty-seven hops.<br/>Nothing is written"]
  pending --> wait --> approve --> replay
  wait --> deny
```

The picture is the four walks of that write. The pending card is the first stop. The headline is `Approve these fields before the row is written`. The mark is `write pending`. The facts are Northwind, 640, purchase order 900, invoice 4416, tool `record_invoice`, and the AP agent's workload id. The credential line is `Not minted. Waiting for approval.` Postgres had no row 4416 at this point. Approve write and Deny sit under the hop list.

The pending sequence drew 19 hops. The lanes on that card were Person, Agent, SPIRE, Gateway, OpenFGA, and Model. Vault and Ledger were absent. Hop 1 is the prompt. Hop 2 is the model filling the write columns. Hops 3, 4, and 5 open the front door: the person token, the AP agent's workload JWT, and the gateway verifying that program token.

![Hops 1 to 5 on the pending card. Hop 1 is the 4416 prompt. Hop 2 is the model filling the write columns. Six lanes run across the top.](./linkedin/figures/record-hops-open.png)

The rest of the front door and the resource door follow, the same proofs as on Ask. Hops 16, 17, and 18 check `tool:record_invoice`. Hop 19 is `The write is waiting for the person`. The note under it says Vault is not called yet. The row is written only after the person approves these exact fields.

![Hops 16 to 19 on the pending card. Hops 16, 17, and 18 check tool:record_invoice. Hop 19 is the wait. Vault is not on that sequence.](./linkedin/figures/record-hops-wait.png)

Approve write continues the same list. The recorded card drew 30 hops. The lanes now include Vault and Ledger. Hop 20 is the person approving these fields. The resource door and OpenFGA run again on `record_invoice`.

![Hops 19 to 21 on the recorded card. Hop 20 is the person approving these fields. The lanes now include Vault and Ledger.](./linkedin/figures/record-hops-approve.png)

Hop 27 records the approval a second time, bound to the person, the program, the tool, the field digest, and the token. Hop 28 is the gateway fetching its own workload JWT for Vault. Hop 29 is Vault minting `ap-invoice-record`, then taking it back. Hop 30 is the INSERT. The headline is `Invoice 4416 recorded`. The credential line is `Vault role ap-invoice-record, revoked before this result`. The ledger line is `Row written. Credential revoked before the result returned.` `payable` is not on this card.

![The Record screen after Approve. The headline is Invoice 4416 recorded. The Vault role was revoked before the result returned.](./linkedin/figures/record-hops-recorded.png)

![Hops 27 to 30 on the recorded card. The person approved these fields. Vault minted a write login, then took it back. The gateway inserted the row.](./linkedin/figures/record-hops-vault.png)

Replay this write is the next stop. The screen drew 38 hops. Hop 31 and hop 38 are red: the same write token was presented again. The headline is `The replayed write was refused`. The authorization line is `this write token was already used`. The ledger line is `Not written.` The count for invoice 4416 stayed 1.

![Hop 31 on the replay sequence. The caption is red. The same write token was presented again.](./linkedin/figures/record-hops-replay-open.png)

![Hop 38 at the end of the replay sequence. The caption is red. A write token writes once.](./linkedin/figures/record-hops-replay-hops.png)

Deny is the other stop. "Record invoice 4418 for Northwind, 210 dollars, purchase order 900." came back pending, with 19 hops, the same wait as 4416. Deny then drew 27 hops. Hop 20 and hop 27 are red: the person denied this write. The note says Deny writes nothing. Vault is not called. Vault and Ledger stay off that sequence. The headline is `The person denied this write`. The ledger line is `Not written.` A `SELECT` for 4418 returned zero rows.

![The Record screen after Deny on invoice 4418. The headline is The person denied this write. The ledger line is Not written.](./linkedin/figures/record-hops-deny.png)

![Hop 20 on the Deny sequence. The caption is red. The person denied this write.](./linkedin/figures/record-hops-deny-open.png)

![The end of the Deny sequence. Hop 27 is red. The note says Deny writes nothing. Vault is not called.](./linkedin/figures/record-hops-deny-hops.png)

Those walks are how the Record screen is used for study. One sentence, then Approve or Deny, and the hop list shows where the write waited, where Vault appeared, and where a red hop stopped the insert. The product reasons for that wait stay in [the agent proposes, a person approves](#approve). The insert itself stays in [the record article](#record). The Ask sequence stays in [the hop article](#hops).

The auditor still keeps the signed file. On the same laptop run, the pending call left a line with `decision` pending, `vault_login` false, and the reason `Waiting for the person to approve these fields.` The approved insert left a line with `decision` allow, `recorded` true, `vault_login` true, and invoice 4416. Replay left a line with `decision` block, `vault_login` false, and the reason `this write token was already used`. Deny left a line with `decision` block, `vault_login` false, and the reason `The person denied this write. Nothing was written.` Those lines are what a later review opens. The coloured sequence is how a person sees the same write while the lab is running.

Here is what the sequence does not prove. The screen is the lab demo. A customer's agent takes those calls and does not have to draw hops. The lab person token is HMAC. The person menu is not a login. The approval is a second call from the same agent program. The gateway still cannot tell a person's click from the agent program sending that id on its own. [The agent proposes, a person approves](#approve) is that limit. [Syndic in five minutes](./SECURITY_OVERVIEW.md#what-the-checks-do-not-show) is the reviewer list.

For a reader who wants the short version: record one invoice, read the wait at hop 19, Approve and watch Vault appear, then Deny or Replay and watch the write stop. The hops teach the write. The file is the record.

https://github.com/marifort/syndic

<a id="binding"></a>

Cover: [header-binding.jpg](./headers/header-binding.jpg)

## Binding the exchanged token: DPoP on POST /mcp

This follows [where the sequence stops](#stops). That article names the two-minute bearer tokens among what the lab does not prove. [The hop article](#hops) is the Ask sequence. This article is the next control on a read: the exchanged token is bound to a key the caller holds, so a stolen string is not enough.

DPoP is Demonstrating Proof-of-Possession, RFC 9449. A bearer token is a string: whoever holds `Authorization: Bearer` and a matching workload JWT can call `POST /mcp` until the two minutes expire. DPoP binds that token to a key pair. The caller keeps the private key. At token exchange, and again on each tool call, the caller sends a short signed proof in the `DPoP` header. The proof names the HTTP method, the URL, the time, and a fresh id. On a tool call it also carries `ath`, the hash of the access token. The gateway checks the signature, then checks that the proof key is the key named in the token as `cnf.jkt`. The token type on the wire is `DPoP`, and the call uses `Authorization: DPoP`. A copied token without that private key does not open the door.

The default lab leaves that binding off. `./scripts/bootstrap.sh` and `./scripts/review/all.sh` do not turn it on. The proof is a separate run on the same stack: `./examples/dpop-mcp/run.sh`. On 28 Dec 2026 this laptop ran that script after the lab was up.

```mermaid
sequenceDiagram
    participant Thief
    participant Gateway
    Note over Thief,Gateway: Default lab. Stolen on-behalf-of token and workload JWT
    Thief->>Gateway: POST /mcp with Bearer and X-Workload-SVID
    Gateway->>Gateway: act matches the workload. The read lives until expiry
```

```mermaid
sequenceDiagram
    participant Agent
    participant Gateway
    Agent->>Agent: Generate a DPoP key pair. The private key stays with the caller
    Agent->>Gateway: POST /oauth/token with a DPoP proof
    Gateway->>Gateway: Verify the proof. Issue the token with cnf.jkt
    Agent->>Gateway: POST /mcp with Authorization DPoP and a fresh proof
    Gateway->>Gateway: Check htm, htu, ath, and that the proof key matches cnf.jkt
```

The first picture is the lab as it ships. The gateway already refuses a bare person token at the tools. It requires the exchanged token and a fresh workload JWT whose subject matches `act`. That stops one program from replaying another program's token. It does not stop someone who stole both strings from repeating a read until the two minutes expire.

The second picture is the example. The client makes an RSA key. At token exchange it sends a DPoP proof for `POST /oauth/token`. The gateway writes the key thumbprint into `cnf.jkt` and returns token type `DPoP`. The later `match_invoice` call sends `Authorization: DPoP` and a new proof whose `ath` is the hash of that token. The gateway checks the method, the URL, the hash, and that the proof key is the same key named in the token. Alice's Northwind 9800 question still returns `Pay invoice 4411`.

The same script then tries two refusals. An exchange with no DPoP proof is refused. A bound token presented with a proof from a different key is refused, because the thumbprint does not match `cnf.jkt`. The workload JWT is still required. DPoP sits beside that check.

Here is what the example does not prove. Entra and Okta did not issue these DPoP-bound tokens. The default compose file leaves the binding off. If malware sits inside the agent process, it can still use the private key that process holds. Binding shrinks the replay of a stolen token string. Workload identity stays. A write still waits for Approve.

For a reader who wants the short version: the lab read is two bearer strings with a two-minute life. The example adds a key. The stolen strings without that key do not open `POST /mcp`.

https://github.com/marifort/syndic

<a id="step-up"></a>

Cover: [header-step-up.jpg](./headers/header-step-up.jpg)

## Binding the person on a write: a step-up stamp before Approve

This follows [the DPoP article](#binding) on a read and [the Record hops](#record-hops) on a write. [The agent proposes, a person approves](#approve) is the product limit: Approve is still a second call from the same agent program. The gateway binds the person, the actor, the tool, the field digest, and the write-token id. It does not yet take a fresh proof from the identity provider that the person stepped up.

Step-up here is RFC 9470, the OAuth 2.0 Step Up Authentication Challenge Protocol. A login token says the person signed in. A write can ask for a stronger or fresher proof of that same person. The resource answers HTTP 401 with `insufficient_user_authentication`, and it names the authentication context it needs (`acr_values`) and how recent that authentication must be (`max_age`). The client sends the person back to the identity provider. After that check, the new token carries `acr`, the authentication context, and `amr`, the methods used. RFC 8176 names those method values, including `mfa`. The resource accepts the call only when that proof is present. CIBA is a different flow: the client asks the identity provider to reach the person on another device. This article is the challenge on the write itself.

The default lab leaves that stamp off. The proof is `./examples/step-up-record/run.sh`. On 28 Dec 2026 this laptop ran that script on the same stack.

```mermaid
sequenceDiagram
    participant Agent
    participant Gateway
    Agent->>Gateway: record_invoice with approval_id, from the same program
    Gateway->>Gateway: take_approval. No separate identity-provider proof
    Note over Agent,Gateway: The product today binds the fields. It does not bind a fresh person proof
```

```mermaid
sequenceDiagram
    participant Agent
    participant Gateway
    participant Stamp as Lab stamp
    participant Vault
    Agent->>Gateway: record_invoice with no approval_id
    Gateway-->>Agent: pending, approval_id, the same fields
    Agent->>Stamp: person and approval_id
    Stamp-->>Agent: short-lived stamp naming that person and that approval
    Agent->>Gateway: record_invoice with approval_id and the stamp
    Gateway->>Gateway: Check the stamp, then take_approval
    Gateway->>Vault: INSERT, then revoke the role
```

The first picture is Record as it ships. The write waits. Approve sends the approval id back on the same agent path. The fields are bound. The click is not a second identity-provider event.

The second picture is the example. The first `record_invoice` still returns pending. A small lab stamp then signs a short-lived token that names Alice and that approval id, with `acr` `step-up` and `amr` containing `mfa`. Those are the two claims RFC 9470 expects on the later token. The approving call has to carry that stamp. The gateway checks the person and the approval id, then takes the approval, mints the Vault role, inserts the row, and revokes the role.

The same script then tries three refusals. Approve with no stamp is refused. A stamp that names Bob is refused. A stamp for a different approval id is refused. The write token is still single use.

In production the lab stamp is gone. Entra or Okta issues the proof. On Approve the gateway is the RFC 9470 resource. If Alice's current access token is only the earlier login, the gateway returns HTTP 401 with `insufficient_user_authentication`, the `acr_values` it needs, and `max_age`. The Ask screen sends Alice to the identity provider. She completes the challenge there: Entra Conditional Access, or an Okta authentication policy, with MFA. The provider issues a new access token signed with its own keys. That token names Alice and carries `acr`, `amr`, and `auth_time`. The gateway verifies the signature against the provider JWKS, the same check it already uses for the login token, and reads those claims. Approve then takes the pending approval, which is already bound to Alice, the program, the fields, and the write-token id. There is no `STEP_UP_SECRET` and no second stamp.

```mermaid
sequenceDiagram
    participant Ask
    participant Gateway
    participant IdP as Entra or Okta
    participant Alice
    participant Vault
    Ask->>Gateway: Approve with the current login token
    Gateway-->>Ask: 401 insufficient_user_authentication, acr_values, max_age
    Ask->>IdP: Send Alice back for step-up
    Alice->>IdP: MFA
    IdP-->>Ask: New access token with acr, amr, and auth_time
    Ask->>Gateway: Approve with the new token
    Gateway->>Gateway: Verify JWKS, acr, amr, and auth_time. take_approval
    Gateway->>Vault: INSERT, then revoke the role
```

The third picture is production. The Ask screen retries Approve only after the identity provider has issued a new token. The gateway checks that token with the provider keys. Vault still mints the write role for one insert.

The lab stamp copies `acr` and `amr` onto a separate HMAC token, and it also names the approval id, because the mock is a stand-in the agent can call. A production identity-provider token names the person and the authentication event. The approval id stays on the gateway's pending record.

Here is what the example does not prove. The stamp is a lab stand-in with a shared secret. The agent can ask the stand-in for a stamp. No person sat at a second device. Entra Conditional Access did not challenge Alice. The gateway also skips the RFC 9470 challenge: it does not return `insufficient_user_authentication`, and it does not send the client back to the identity provider. The lab only shows the hook: Approve waits for a fresh person proof before Vault mints the write role.

For a reader who wants the short version: Record still waits for Approve. The lab uses a stamp. Production uses a new Entra or Okta access token after Alice steps up. A missing proof, the wrong person, or a stale login does not write the row.

https://github.com/marifort/syndic
