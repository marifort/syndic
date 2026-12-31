# The product

Syndic is a gateway an access team runs in front of an agent. A person asks a finance question. An approved agent calls the gateway on that person's behalf. The gateway checks who may call, reads the published rule, reads the ledger with a credential that dies before the answer returns, and writes a decision the auditor can keep. The model writes the explanation. The customer's ERP pays the invoice.

Accounts payable is the first workflow. One published rule answers "Can we pay this invoice?" Another answers "Can we accept this goods receipt?" The person selects the rule. The fact in the record is `payable`. The sentence under it is the model's.

This page is the product. The worked examples are in [Use cases](./USE_CASES.md). The lab that demonstrates them on one machine is in [Demo](./DEMO.md). The lines that lab prints are in [Step by step](./STEP_BY_STEP.md). The person's token and the audit line are in [Contracts](./CONTRACTS.md).

## What it is for

A clerk asks, "Can we pay this invoice?" An agent is ready to answer. The access team will allow that only if they can see who asked, which program called, which written rule applied, and that the database password was gone before the answer came back.

Syndic is that door. It does four jobs.

1. It names the person and the program. Alice in accounts payable asked. The accounts-payable agent called. Bob in engineering stops at the door and never receives a token.
2. It applies the published rule the caller named, or every published rule when the caller names none, to the row in the ledger. The yes or the no is `payable`. The model does not get to change that flag.
3. It borrows a database password for that one read and revokes it before the answer is sent. The answer contains the row and the flag. It contains no password.
4. It writes the decision down. Later, an auditor can open who asked, which agent called, which clause applied, what the ledger said, and whether the invoice was payable.

The model still writes the paragraph the clerk reads. The company's payment system still sends the money, after a person acts on the decision.

## If it is not there

The agent project sits in security review. The demo can look right, and the access team still cannot sign off. They cannot show the following.

- The model never held the database password.
- A person outside accounts payable cannot ask the question.
- A payroll file stays closed when the question is about paying an invoice.
- The yes or the no came from the published rule and the ledger row.
- The password was already revoked when the answer left the gateway.
- Months later, an auditor can still open that same decision.

Without those proofs, the company has two ordinary choices. Leave the check on a clerk's desk. Or give the agent a database login that lives past the question, and a log that cannot tie the answer to the person, the rule, and the row. The review stops on either choice. The invoice work goes back to the person, and the agent stays switched off.

## What it is not for

Paying the vendor stays with the ERP. A person still decides to act on `payable`. Syndic records the decision and stops there.

Company policy stays with the controller. They submit the rule file. The auditor publishes it. Syndic runs that file. It does not invent a new payment policy from the model's memory.

Identity, workload names, the ledger, and the place passwords are minted stay with the customer. Syndic calls them. The image does not contain them.

Questions outside the rule stay outside. "What is staff compensation?" returns no accounts-payable clause, does not open the payroll memo, and does not read the ledger.

The paragraph is optional. If the model is down, the headline and `payable` are still there. The missing piece is the sentence, not the decision.

Ask, Record, and Decisions are the demo, on one port, and that page stays in the image. A customer's agent takes its calls. [The demo page](#the-demo-page). Recording an invoice does not set `payable` and does not pay the vendor. The rule screen is product, and it is a separate process from the gateway. What the customer keeps is under "What the customer runs." What the laptop substitutes, and how their services take that place, is under "The lab" and "Replacing the lab."

Syndic does not take in a general MCP tool gateway. The Marifort Gate tool check allows or denies a call from a bearer token and a group list, and it can forward that call to a general MCP server such as a filesystem. Syndic's `POST /mcp` stays the accounts-payable door. The published rules name the tools: `search_policy`, `match_invoice`, `match_receipt`, `record_invoice`, and `list_decisions`. OpenFGA decides the person and the program. Vault mints the role for the connector that rule names. The published rule sets `payable`.

There is no SQL console in the product. Postgres is the ledger. The screens do not open a prompt, and the lab does not publish port 5432. A console attached to the Postgres container from outside, including one Docker Desktop shows, is a viewer of that same database. It is not a Syndic process.

`tool:console` in OpenFGA is the permission to enter the front door. The gateway asks it on `POST /oauth/token`. A pass mints the two-minute token. A later tool is checked again on its own name. [Who may call](#who-may-call) is that check.

## Who uses it

| Who | What they own |
|-----|----------------|
| Access team | The gateway, the authorization model, the workload identities, and the decision log. This is the buyer |
| Controller | The question, and the rule file that states when an invoice is payable. They submit the draft. The menu id is `controller`, and it is not an OpenFGA user |
| Directory editor | Who may call. In the lab the menu id is `openfga`, and it is not an OpenFGA user. Users, Tuples, and Model are that screen. A customer's directory takes its place |
| Clerk | Asks the question. In the reference data that person is Alice, in accounts payable |
| Auditor | Reads the decision log and publishes a rule the controller submitted. In the reference data that person is `auditor`, in the access group. Alice cannot read that log |
| Agent | The customer's program. It holds the person's exchanged token and its own workload identity. It calls the tools. The model server is a different process and holds neither |
| ERP | Sends the payment, after a person acts on the decision. Syndic has no payment tool |

## The AP agent

The AP agent is the program allowed to call the gateway for a person in accounts payable. Alice asks. The agent carries two proofs: Alice's identity, and its own workload identity, `spiffe://syndic.example/workload/ap-agent`. OpenFGA admits the exchange only when the person is an `asker` on `tool:console` and the program has an `executor` tuple there. Each later tool checks those two relations again on its own name. The reference store names the AP agent. Bob in engineering, and the notes bot at uid 1002, stop before any ledger call.

## The demo page

The page on port 8787 stays in the image. It is the AP agent, for the demo. Ask, Record, and Decisions are that program calling the gateway. The person menu leaves each person with their own screens: the clerk sees Ask and Record, Bob sees Ask, the controller sees the rule draft and the connector, the directory editor sees Users, Tuples, and Model, and the auditor sees Decisions, the rule publish, and the parameters the gateway is using. Policy on the same page is a window onto the Rules process: the page forwards `/policy/` to port 8789, and the process that writes the file stays separate. Vault, SPIRE, and Postgres keep their own screens.

In a deployment, the customer's agent takes those calls. It carries the same two proofs the page carries: the person's assertion, and a workload token for a program OpenFGA allows as `executor`. It posts `POST /oauth/token`, then calls the tools. The model writes the sentence or fills in the invoice fields. It holds neither the exchanged token nor the workload JWT. Their agent does not publish the rule file. The Rules process stays. The controller submits the file, and the auditor publishes it.

On the laptop the page runs as Unix uid 1001, so SPIRE names it `ap-agent`. Their SPIRE can attest a Kubernetes service account, or another proof they already use, and issue a workload token in their trust domain. The uid entries are how one machine produces that token. The gateway still checks the token it receives.

## What you receive

One container image, tagged `syndic`. Pull `ghcr.io/marifort/syndic:1.3`, or build it from this repository with `docker build -t syndic .` The default command is the gateway. It listens on port 9090. The process user in the image is uid 1003.

The product is two commands.

| Command | What it is |
|---------|------------|
| `python -m gateway` | Token exchange, the tools, the rule check, the ledger read, the audit line. Port 9090 |
| `python -m gateway check` | Run as the gateway. Joins that process's SPIFFE ID, the Vault roles, the published rules, and the tuples. The lines, the config file, and what minted and revoked mean are in [Check](./CHECK.md) |
| `python -m gateway publish` | The Rules tab, on port 8789, in its own process. It publishes the file the gateway runs |

The same image includes the demo, so the reference questions can be shown from the thing you ship. [The demo page](#the-demo-page) is that page. [The lab](#the-lab) lists what each piece stands in for, and [Replacing the lab](#replacing-the-lab) is how their own services take that place.

| Command | What it stands in for |
|---------|------------------------|
| `python -m gateway demo` | The demo page on port 8787. Ask, Record, and Decisions are the AP agent's calls. Their agent takes those calls. Record calls the gateway tool `record_invoice`. Policy forwards to the Rules process |
| `python -m gateway install` | The first load of an OpenFGA store: the model, the tuples from `policy/tuples.yaml`, and the check that writes `FGA_STORE_ID` and `FGA_MODEL_ID` |

One image is the thing you ship. Ask, Record, and Decisions share the token exchange, the MCP client, and the SPIFFE call with the code a customer's agent calls. A second image would be a second thing to version. A deployment runs the gateway and the Rules process, and their agent takes the page's calls. The page can stay installed beside that, as the demo of the same calls.

## What the customer runs

Two processes. The gateway is the door an agent calls. The policy process is where a controller submits the rule that door runs, and where an auditor publishes it. The rule screen belongs in the product. It does not belong inside the gateway process. The policy process writes files and talks to OpenFGA. In the lab it runs as root, SPIRE does not name it, and it never holds a database role. The gateway is the workload that can mint one. Keeping the editor off that workload is the point of the split.

| Piece | Where it lives | What a customer keeps |
|-------|----------------|------------------------|
| Gateway | `python -m gateway` | The call. Person and program, the published rule, one ledger read, the role revoked before the answer, the audit line |
| Rules tab | `python -m gateway publish` | Draft, review, fixtures, hit policy, decision table, version, reload. The controller submits. The auditor publishes. A failed publish leaves the previous rule running |

The same image also carries the demo and the lab. The demo page stays so the questions can be shown. The rows below are what a customer's own services take over. [Open source and commercial](#open-source-and-commercial) is that boundary as a license split.

| Piece | Where it lives | What it stands in for |
|-------|----------------|------------------------|
| Users, Tuples, Model | The policy process, beside the Rules tab | A directory, and a model file that waits for the next install. The person menu is the lab's way of choosing who may edit |
| Ask, Record, and Decisions | `demo` | The customer's agent, shown on the demo page. Alice, Bob, the auditor, invoices 4411–4413, and receipts 12–14 are the reference data |
| Payroll memo | `corpus/payroll/staff-pay.md` | A closed corpus. The check that refuses to open it is the gateway's |

Three things on that product are what an access team can take into a project.

The decision record is one line per question: who asked, which program called, which rule version ran, which corpus was refused, whether the database role was revoked, and what `payable` was. `list_decisions` returns that line. The ask screen's Decisions tab is the lab view of a copy. The gateway file is the record.

One connector is one `SELECT` in a file, a list of columns the filter may name, a list it must not name, a Vault role that can read only that query's tables, a revoke before the result is built, and a published rule that sets the flag. `invoice` and `receipt` are the two in this repo. A further table is another file of that shape. The payroll refusal is that shape pointed at a corpus.

The rule publish is the Rules tab. The fixtures have to pass, the version moves with the decision, and the audit line stores that version. The model writes the filter and then the sentence. It does not set the flag.

A general tool check, the kind that allows a call and forwards it to some other server, is a different product. Syndic stays the finance door: the flag, the credential that dies before the answer, and the record of both.

The command and the Unix uid decide who the process is. The gateway is the workload that can mint a database role. The policy process writes files and talks to OpenFGA, and it is not that workload. In the lab compose file the gateway container runs as uid 1003, so SPIRE names it `pay-gateway`. The lab screen runs as uid 1001, so SPIRE names it the AP agent. The policy process runs as root and SPIRE does not name it. Docker therefore shows four containers from the image `syndic`. The planner container runs as uid 1004, so SPIRE names it `planner-agent`. Vault, SPIRE, OpenFGA, and Postgres are their own images.

Inside the image:

| Path | What it is |
|------|------------|
| `/opt/app/gateway` | The gateway, the policy process, the demo screens, and the OpenFGA installer |
| `/opt/app/rules/ap.pay.yaml` | Pay an invoice. Version 1. Connector `invoice` |
| `/opt/app/rules/ap.receive.yaml` | Accept a goods receipt. Version 1. Connector `receipt` |
| `/opt/app/model/authorization-model.json` | The authorization model `install` writes |
| `/opt/app/web` | The ask page, the record page, and the policy page |
| `/opt/app/corpus/payroll/staff-pay.md` | The payroll memo. It is on disk so a closed corpus is visible. A question does not open it |
| `/usr/local/bin/spire-agent` | The client the process uses to fetch its own workload JWT |

Vault, SPIRE, OpenFGA, Postgres, and the model server are not in the image. The customer already runs those, or the lab compose file starts reference copies so the reference questions can be shown on one machine. The variable names are in `conf/gateway.env.example`. `conf/demo/` is the laptop, and compose loads it. `conf/real/` is the same files with the customer's addresses left blank. What the caller sends, and what comes back, is in [Plain English](./PLAIN_ENGLISH.md). The person-token contract and the audit-line contract are in [Contracts](./CONTRACTS.md).

## Open source and commercial

This repository is licensed under the Apache License, Version 2.0. That grant covers everything in this tree, which is what an access team reads in order to sign off. The login in front of Rules, the directory join, and a signed copy of the audit line are in [Syndic fittings](https://github.com/marifort/syndic-fittings). They are not in this image.

| Open | What an access team can read |
|------|------------------------------|
| Gateway | Token exchange, the five tools, the rule evaluator, the connectors, the revoke before the answer, the audit line |
| Rules process | Draft, fixtures, version, reload. The file the gateway evaluates |
| Demo page | The page on port 8787, the compose file, the reference invoices and receipts, the uid entries. The acceptance questions can be run from the image |
| Authorization model | `model/authorization-model.json` and the reference tuples, including the notes-bot denial |

The proofs the access team signs off are in the gateway: who asked, which program called, which rule version ran, and that the password was gone before the answer came back. That code stays open so they can read it. [Replacing the lab](#replacing-the-lab) is what a customer's own services take the place of, and which of those replacements are a change in the gateway.

## Where this stands

This is the state of the image on 21 Dec 2026. The review on 18 Dec 2026 is still the issuer, fail-closed, and check run. [Demo](./DEMO.md#review) is that script. [Check](./CHECK.md) is the operator command it runs. The two fittings a deployment uses without changing the call are in [Contracts](./CONTRACTS.md): the person's token, and the audit line. Both are environment and a file.

### What is in the image

Four checks are in the gateway. The lab still has the stand-ins beside them.

The person's token has two paths. The lab signs it with `IDP_JWT_SECRET`. The token needs `sub`, a non-empty `groups` list, audience `pay-gateway`, and `idtyp` `user`. When `IDP_ISSUER` is set, the gateway checks the issuer, the audience, the expiry, and the signature against a cached JWKS. An unknown key id is fetched once. `alg: none` is refused. HMAC is refused on that path, including when the lab secret is still set. `idtyp` `app` is refused. A verified issuer token with no `idtyp` is treated as a person when `sub` and `groups` are present. A `groups` claim that is one string is read as a list of one. `sub` is 1 to 64 characters from letters, digits, `.`, `_`, and `-`. `python -m gateway check` refuses to pass when `IDP_ISSUER` and `IDP_JWT_SECRET` are both set.

The program's token has two paths. The lab token is a SPIFFE JWT, checked with the keys at `JWKS_PATH`, audience `GATEWAY_AUDIENCE`, in `TRUST_DOMAIN`. A projected Kubernetes service-account token is accepted beside it when `WORKLOAD_ISSUER` is set. The keys come from `WORKLOAD_JWKS_URL` or `WORKLOAD_JWKS_PATH`. The subject has to be `system:serviceaccount:<namespace>:<name>`. The audience is `GATEWAY_AUDIENCE`. HMAC and `alg: none` are refused. OpenFGA's agent name is the service-account name after the last colon, so `system:serviceaccount:ap:ap-agent` is `agent:ap-agent`. The gateway's own login to Vault stays a SPIFFE JWT. A JWT that is neither a SPIFFE JWT nor that service-account token is refused.

The exchanged token is signed by a key only the gateway holds. The first start writes `/opt/app/state/obo-private.pem`, mode `0600`. `GET /oauth/jwks` publishes the public key, `kid` `syndic-obo`, `alg` `RS256`. HMAC and `alg: none` are not accepted as that token. A gateway-signed token presented again as the person's assertion is refused as already exchanged. There is no `OBO_JWT_SECRET`.

`BIND_DPOP` selects the bound version of that token. On, the caller sends a DPoP proof at exchange and on each tool call, and the gateway writes `cnf.jkt`. Off, the token is a bearer token. Default lab sets `BIND_DPOP=1` on the gateway and on the Ask page. `./scripts/bind-dpop.sh on` or `off` writes those files and recreates gateway, planner, and web.

When Vault or OpenFGA does not answer, the call is refused. The audit line has `decision` `block`, `vault_login` false, and no lease id. The reason is `Vault is unavailable. The call is refused.` or `OpenFGA is unavailable. The call is refused.` A role that was already minted is revoked before that line is written. A revoke that itself fails is a hop on the same line. `GET /health` stays up and does not call either service. `python -m gateway check` prints the same sentence, then `The refusal is written to the audit line.`, then `check failed`.

A passing check mints each role a published connector names, and each write role, runs that role's query, stamps the session with the person in the check config, revokes the login, mints a second login of the same role, and reads `pg_roles`. The success line is `minted <role> and revoked, query ran, stamped <person>, absent from pg_roles`. On this lab the person was `alice`, and the roles were `ap-invoice-match`, `ap-product-match`, `ap-receipt-match`, `ap-vehicle-match`, `ap-invoice-record`, `ap-product-record`, and `ap-vehicle-record`. The warning that `ap.pay` can give `invoice has no purchase order`, and no fixture produces it, stayed a warning. The last line was `check ok`.

The same run asked as Alice on the lab HMAC path and got `Pay invoice 4411`. It then pointed the check at a closed port. Vault's refusal and OpenFGA's refusal each ended `check failed`. It then served a JWKS inside the gateway container, exchanged an RS256 token for Alice, refused an HMAC token and an `alg: none` token while that issuer was set, and put the lab HMAC path back. Alice's question passed again. That issuer was a key generated for the run. It was not Okta and it was not Entra.

On 19 Dec 2026 this laptop pointed the gateway at a Microsoft Entra issuer, left the HMAC key unset, and exchanged one Entra access token for the AP agent. OpenFGA allowed the call. `match_invoice` returned `Pay invoice 4411`. The ledger session was stamped with the Entra person id. Later the same day, while that issuer was set, a lab HMAC token was refused with `HMAC is refused`. The lab HMAC path was then put back, and Alice's question passed again. The Ask page still signs HMAC unless `ASK_OIDC_ISSUER` is set. That run was a lab tenant, not a customer's issuer.

On 20 Dec 2026 this laptop pointed the gateway at a lab Okta authorization server, left the HMAC key unset, and exchanged one Okta access token for the AP agent. OpenFGA allowed the call. `match_invoice` returned `Pay invoice 4411`. The ledger session was stamped with the Okta person id. While that issuer was set, a lab HMAC token was refused with `HMAC is refused`. The lab HMAC path was then put back, and Alice's question passed again. That run was a lab org, not a customer's issuer.

A write does not insert on the first call. The gateway returns the coerced fields and an approval id, waits up to 120 seconds, and mints the Vault role only after the person approves those exact fields. Deny writes nothing. The write token id is single use. A second program may exchange an already issued token once. The person stays `sub`. The chain stops at two hops. In the lab that second program is the planner agent, uid 1004. OpenFGA lets it enter `tool:console` and does not let it call a ledger tool.

46 unit tests now run in `tests/` (`test_review.py`, `test_audit_login.py`, `test_edge_cases.py`, `test_approval_chain.py`, and `test_binding_lab.py`), covering issuer checks, signed audit chain tampering, Ask login cookies, confused-deputy and algorithm-confusion refusals, SQL/`LIKE` filter boundaries, mid-call Vault lease revocation, write approval, write-token replay, a two-hop delegation chain, and DPoP proof checks, and `docker build -t syndic .` produces the image. `.github/workflows/ci.yml` runs those two jobs on every push and pull request. A push publishes `ghcr.io/marifort/syndic`. A pull request builds the image and does not push it. On 19 Dec 2026 the hosted workflow ran both jobs on `9cfa3e5` (when the suite had 13 tests) and both succeeded. On 21 Dec 2026 this laptop ran all 42 tests then in the suite, then the lab page: direct Ask and planner Ask both returned `Pay invoice 4411`, Deny left invoice 4418 unwritten, Approve wrote invoice 4416 once, and Replay refused that write token. The named tests and that table are in [Syndic in five minutes](./SECURITY_OVERVIEW.md#the-new-checks). The printed lines are in [Step by step](./STEP_BY_STEP.md).

On 19 Dec 2026 this Mac ran `./scripts/down.sh` and then `./scripts/bootstrap.sh`. The images were already on disk. Bootstrap finished in 35 seconds. The lab screen answered `Pay invoice 4411`. A first clone that still has to pull the images was not timed.

### What is not done

The issuer path has not been run against a customer's identity provider. This laptop has run it against a lab Entra tenant and a lab Okta org. The service-account token has been checked in the unit tests. It has not been presented by a Kubernetes cluster. The gateway's Vault login has not been moved off SPIFFE.

The audit file at `AUDIT_PATH` is a signed JSON line. Each line holds a hash of the line before it. `GET /audit/jwks` is the public key. A changed line fails the signature or the chain.

One Vault login per call has not been timed under load. The fit is a question where the reviewer cares more about the dying credential than about how many questions a minute the gateway can answer.

The person menu on the lab is still how the controller, the directory editor, and the auditor are chosen. A login in front of the Rules process is not in this image. That login is in [Syndic fittings](https://github.com/marifort/syndic-fittings). The Rules process still trusts the `person` field in the request.

OpenFGA tuples in the lab are written by hand. A directory join from Entra or Okta groups is not in this image. That join is in [Syndic fittings](https://github.com/marifort/syndic-fittings).

A write still waits for Approve. Default bootstrap leaves `BIND_STEP_UP` off. The Record screen sends Approve without a stamp. The lab example `examples/step-up-record/` is a mock HMAC stamp. It is not an Entra or Okta challenge.

There is no Helm chart in this tree. The service-account token has not been presented by a live cluster.

The review script's issuer, the closed-port check, and the Alice question were this laptop's compose stack. They were not a customer's SPIRE, Vault, OpenFGA, or ledger.

### Future steps

These four sit after the current lab. DPoP is already on the default path, and `BIND_DPOP` can turn that binding off. These four are not.

1. **Step-up on Approve, against Entra or Okta.** Record already waits for a person. The reviewer page still says the gateway cannot tell a person's click from the agent sending the approval id. A real identity-provider challenge on Approve closes that hole. On Approve, require a fresh Entra or Okta token with `acr`, `amr`, and `auth_time`. Refuse a missing proof, the wrong person, or a stale login. Leave the lab stamp as the laptop stand-in until that issuer path is live. DPoP binds the token on a read. Step-up binds the person on a write.
2. **A login on the Rules process.** Today the controller and auditor are a person menu. A sale needs the controller to submit and the auditor to publish as themselves. Until that login is in front of Rules, the process still trusts the `person` field in the request.
3. **Kubernetes workload identity, proven on a cluster.** The gateway already accepts a service-account token in tests. A Helm chart and one live cluster run is what a platform team will ask for. Set `WORKLOAD_ISSUER` and the JWKS, present one projected token from a real cluster, and run one question. The gateway's own Vault login stays a SPIFFE JWT until that login is changed on purpose.
4. **Directory join from Entra or Okta groups.** OpenFGA tuples written by hand are a lab. A buyer wants group membership from the identity provider they already run. The join writes those groups into OpenFGA. The gateway still decides the person and the program from the tuples it holds.

### Free Entra and Okta licenses

The lab issuer runs on 19 Dec 2026 and 20 Dec 2026 used an Entra ID Free tenant and an Okta Integrator Free Plan org. Those same free licenses can prove three of the four future steps. The Kubernetes step does not use Entra or Okta.

| Step | Entra ID Free | Okta Integrator Free Plan |
|---|---|---|
| Step-up on Approve | A lab proof is possible: security-defaults MFA, optional claims `amr` and `auth_time`, and a fresh login. Conditional Access, including authentication contexts (`acrs`), needs Entra ID P1 | Step-up is on this plan: `acr_values`, `max_age`, and `auth_time`. A lab can send Alice back to Okta on Approve and refuse a missing, stale, or wrong-person token |
| Login on the Rules process | The same OIDC login Ask already used. Controller and auditor sign in as themselves | The same OIDC login Ask already used |
| Kubernetes service account and Helm | This step does not use Entra. A local cluster such as kind or minikube is enough for one live run | This step does not use Okta |
| Directory join | Assigned security groups already put GUIDs on the access token. Microsoft Graph can list members of those groups. Dynamic groups need P1. Assigning a whole group to an enterprise app needs P1; on Free, assign the person as a user | The `groups` claim is already on the Syndic access token. The Groups API can feed OpenFGA |

Okta Integrator Free is enough for the three identity steps. Entra ID Free is enough for Rules login, directory join, and a basic MFA challenge on Approve. The Entra Conditional Access version of step-up waits for P1. Kubernetes waits for a cluster.

### What to do next

1. On the customer's issuer, set `IDP_ISSUER` and `IDP_JWKS_URL` or leave the JWKS URL unset so the gateway reads the discovery document. Leave `IDP_JWT_SECRET` unset. Exchange one person token, then run `python -m gateway check` on their Vault and their ledger. A pass stamps their person and shows the role absent from `pg_roles`.
2. When their agent is a Kubernetes service account, set `WORKLOAD_ISSUER` and the JWKS, and run one question. The gateway's own Vault login stays a SPIFFE JWT until that login is changed on purpose.
3. Run `examples/zero-secret-mcp/run.sh` against that same issuer, Vault, and ledger. The example as it ships still mints the person with the lab HMAC key.
4. Ship the signed audit lines to the customer's append-only store. [Syndic fittings](https://github.com/marifort/syndic-fittings) can write a second signed copy. The gateway file is already the signed record.
5. The four product steps after that lab path are in [Future steps](#future-steps): Entra or Okta step-up on Approve, a login on the Rules process, a live Kubernetes service-account run with a Helm chart, and a directory join from Entra or Okta groups.

### What not to add for the pilot

The pilot is one published rule, one connector, and one table. A second tool, a registry of tools, and another policy language are not the next change. The rule language stays `eq`, `present`, `lte`, `gte`, `in`, and `expr`, with fixtures that have to pass before a publish. The model still does not set `payable`.

## What has to be there before a question

| Service | What Syndic uses it for |
|---------|-------------------------|
| Identity provider | Signs the person's assertion. The lab token is HMAC and needs `sub`, a non-empty `groups` list, audience `pay-gateway`, and `idtyp` `user`. When `IDP_ISSUER` is set, the gateway checks the issuer, the audience, the expiry, and the signature against a cached JWKS. `alg: none` and HMAC are refused. `idtyp` `app` is refused. A token with no `idtyp` is a person when `sub` and `groups` are present |
| Workload identity | Names the program. The lab token is a SPIFFE JWT. A projected Kubernetes service-account token is accepted beside it when `WORKLOAD_ISSUER` is set. The gateway fetches its own SPIFFE JWT for Vault |
| OpenFGA | Decides whether this person, through this agent, may enter, call a tool, or read a corpus |
| Vault | Logs in as the gateway's workload identity. The connector's role can read that one query, or insert one invoice. The gateway revokes the role before the tool result is built |
| Ledger | The tables the connector's `SELECT` reads. The caller sends a filter on the identifying columns, not SQL. The gateway evaluates the rule once per row that filter returns |
| Rule directory | YAML files mounted at `RULES_DIR`. The gateway loads them at start and exits if a fixture disagrees with the evaluator. A later publish reloads them when the fixtures pass, and leaves the running rules in place when they do not |
| Model server | Optional, and the agent's to call. The headline and `payable` are already decided when the agent asks the model for the sentence |

## How one question moves

The agent posts the person's token and its own workload token to `POST /oauth/token`. That call is RFC 8693, OAuth 2.0 Token Exchange. The gateway checks both proofs and issues a two-minute token. The person stays `sub`. The program becomes `act`. The person's original token is not forwarded. [Plain English](./PLAIN_ENGLISH.md#rfc-8693-the-token-exchange) is that exchange in the call.

```mermaid
sequenceDiagram
    participant Person
    participant Agent as Agent program
    participant Gw as Syndic gateway
    participant FGA as OpenFGA
    participant Vault
    participant Ledger
    participant Model as Model server

    Person->>Agent: Can we pay Northwind's packing-supplies invoice for 9800? Rule ap.pay
    Agent->>Agent: Workload JWT for the AP agent, and the person's assertion
    Agent->>Gw: POST /oauth/token, audience syndic
    Gw->>FGA: Is this person an asker, and this agent an executor, on tool:console?
    FGA-->>Gw: Allowed, or denied
    Gw-->>Agent: Two-minute token. Subject is the person. Actor is the agent. Audience is syndic
    Agent->>Gw: tools/call search_policy, with the question and rule ap.pay
    Gw->>FGA: tool:search_policy, corpus:ap, and a check that corpus:payroll is closed
    Gw-->>Agent: The clause, or the decline
    Agent->>Gw: tools/list
    Gw-->>Agent: The filter schema: each identifying column, its ops, its value type
    Agent->>Model: The question and those columns. No token
    Model-->>Agent: A where list. Not a SELECT
    Agent->>Gw: tools/call match_invoice, with that where list
    Gw->>FGA: tool:match_invoice
    Gw->>Vault: Log in as the gateway workload
    Vault->>Ledger: Create a role that can SELECT, valid for two minutes
    Gw->>Ledger: Stamp the session with the person's name, then the connector SELECT plus the filter
    Gw->>Vault: Revoke the role
    Gw->>Gw: Run the rule once per row. The hit policy sets payable
    Gw-->>Agent: Each row, its flag, the clause, the statement. No password, role name, or lease id
    Agent->>Model: Those tool results and the headlines
    Model-->>Person: One sentence per headline
```

`initialize` does not check either token. `tools/list` and `tools/call` do. The tool token and the workload JWT both have to be present. The actor inside the token has to be the same SPIFFE ID as the workload header. OpenFGA then decides whether that program has an `executor` tuple on the tool. The token's audience has to be `syndic`. A caller may name one rule. A caller that omits `rule` consults every published rule. The ask screen in the lab always sends a rule id. A decline word on a consulted rule wins over a clause.

The agent's SPIFFE JWT for this exchange uses audience `pay-gateway`. That is the audience of the front door. The gateway fetches a different JWT, audience `vault.syndic.example`, when it logs in to Vault. Vault's role accepts only the gateway's SPIFFE ID.

The exchanged token lives two minutes. The database role lives two minutes, and the gateway revokes it before it builds the result. The name of that role is written to the operator file at `ROLE_PATH`. It is not in the tool result.

## The filter and the SELECT

The `SELECT` is a connector file. `connectors/invoice.yaml` joins invoices, vendors, and purchase orders. `connectors/receipt.yaml` reads receipts and the purchase-order id and description. Each file lists `identify`, the columns a filter may name, and `decide`, the columns the rule must be left to judge. For an invoice those are vendor, amount, and description on one side, and vendor status, purchase order, and remaining balance on the other. For a receipt they are quantity and description, and then purchase order and ordered quantity.

The model returns `{"where": [{"column", "op", "value"}]}`. `eq` is a number. `contains` is text. The gateway refuses a decision column, binds each value, and wraps the file's `SELECT`. The statement is stored on the audit line and shown on the sheet. Zero rows is the rule's `when_missing`, after the role is revoked. Several rows are several flags. "Can we pay Northwind?" is invoice 4411 payable and invoice 4412 not payable, from one filter on the vendor.

A modeled query in a warehouse works the same way: the joins stay in a file, and a person or a model adds filters. Those filters are often allowed to include the column that would have been the decision. This product refuses that, so `payable` stays the rule's. A clerk at a desk still looks up a document by its id. The lab questions leave the id out so the filter has a job. The headlines and the buttons are on the rule, `when_payable`, `when_refused`, `when_missing`, `when_unnamed`, `when_declined`, and `asks`. The ask screen reads them. It does not keep a pay sentence and a receipt sentence of its own.

A new table is a new file in `CONNECTORS_DIR` and a Vault role whose grant matches that `SELECT`. It is not a change to the ask screen.

## Recording an invoice

Recording is the tool `record_invoice`. The lab's Record tab is on `python -m gateway demo` at port 8787, and a customer's agent replaces that screen. The tool is the same call either way. A clerk types a sentence, such as "Record invoice 4416 for Northwind, 640 dollars, purchase order 900." The model turns that sentence into vendor, amount, purchase order, and invoice number. It does not receive the exchanged token or the workload JWT, and it does not write SQL. The first `record_invoice` call returns those fields and an approval id. The row is written only after the person approves those exact fields. Deny leaves the ledger unchanged. The write token id is single use.

The columns, the checks, the insert, the examples, and the sentence under the prompt are the `write` block in `connectors/invoice.yaml`. The Record screen reads that block. Replacing the file with another connector that has a write, for example a product, replaces the menu, the examples, and the columns the model is asked to fill. The receipt file has no write, so the screen does not offer a receipt. The table, the Vault role, and the OpenFGA tuples still have to exist for that file. The screen does not create them.

The screen then calls MCP `record_invoice` as Alice, with the AP agent's SPIFFE JWT. OpenFGA must allow Alice and that agent on `tool:record_invoice`. The gateway returns the coerced fields and an approval id, and it does not mint a Vault role yet. After Alice approves those exact fields, the gateway logs in to Vault as itself and mints `ap-invoice-record`, the role named on that write. The role can insert into `invoices` and read vendors and purchase orders. The write checks that the vendor exists and that the purchase order, when named, belongs to that vendor, then inserts the row. The gateway revokes the role and returns the stored fields. Deny writes nothing. A second call with the same write token is refused. `payable` is not evaluated. Paying the vendor stays on the ask screen.

Bob has no tuple on `tool:record_invoice`. A vendor or purchase order that is not already in the ledger is refused, and the role is still revoked. An invoice number that is already used is refused.

```mermaid
sequenceDiagram
    participant Person
    participant Agent as Agent program
    participant Model as Model server
    participant Gw as Syndic gateway
    participant FGA as OpenFGA
    participant Vault
    participant Ledger

    Person->>Agent: Record invoice 4416 for Northwind, 640 dollars, purchase order 900
    Agent->>Model: The sentence, and the record_invoice tool
    Model-->>Agent: vendor, amount, purchase order, invoice number
    Agent->>Agent: Workload JWT for the AP agent, and the person's assertion
    Agent->>Gw: POST /oauth/token, audience syndic
    Gw->>FGA: Is this person an asker, and this agent an executor, on tool:console?
    FGA-->>Gw: Allowed, or denied
    Gw-->>Agent: Two-minute token. Subject is the person. Actor is the agent. Audience is syndic
    Agent->>Gw: tools/call record_invoice, with that token and the same workload JWT
    Gw->>FGA: tool:record_invoice
    Gw-->>Agent: pending, approval_id, the coerced fields. Vault is not called
    Agent-->>Person: Approve these fields before the row is written
    Person->>Agent: Approve write
    Agent->>Gw: tools/call record_invoice, with the approval_id
    Gw->>Vault: Log in as the gateway workload
    Vault->>Ledger: Create a role that can INSERT one invoice, valid for two minutes
    Gw->>Ledger: Stamp the session with the person's name. Check the vendor and the purchase order. Insert the row
    Gw->>Vault: Revoke the role
    Gw-->>Agent: The stored fields. No password, role name, or lease id. payable is not evaluated
    Agent-->>Person: Invoice 4416 recorded
```

## The record

Every allowed tool call, and every refusal, appends one JSON line to `AUDIT_PATH`. A success from `match_invoice` carries the person, the agent, the gateway's SPIFFE ID, the tool, `decision` allow, `payable`, the rule id and version, the clause, the invoice fields, the reasons, and a ledger line that says the credential was revoked. A success from `match_receipt` carries the receipt fields the same way: receipt id, purchase order, quantity, and ordered quantity. `vault_login` is true only when Vault was contacted. The Vault role name is on the audit line. It is not in the tool result.

A refusal carries `decision` block, the reason, and `vault_login` false. Bob's refusal is written here. The model is not called.

`list_decisions` returns those lines to a caller OpenFGA allows on `tool:decision-log`. It strips `lease_id` if one was recorded on an error. The auditor's source is the gateway file. The ask screen in the lab keeps a second file, `decisions.jsonl`, which is that page's own copy of each question.

The result the agent shows has `on_behalf_of` set to the person, and `db_application_name` set to the name Postgres read back from the session. Vault does not supply either field.

## When Vault or OpenFGA is down

`GET /health` answers when the process is up. It does not call Vault or OpenFGA.

A question does. If OpenFGA does not answer, the exchange or the tool is refused. If Vault does not answer, the tool is refused, and a role that was already minted is revoked before the refusal is written. The gateway does not build a result. The audit line has `decision` `block` and the reason `OpenFGA is unavailable. The call is refused.` or `Vault is unavailable. The call is refused.`

`python -m gateway check` prints that same refusal, then `The refusal is written to the audit line.`, and exits 1. A pass mints each role, runs that role's query, stamps the session with the person named in the check config, revokes the role, and requires the role to be absent from `pg_roles`.

## The rule

A rule is a YAML file. It names a connector file. `invoice` returns vendor, status, purchase order, amount, remaining balance, and description, through Vault role `ap-invoice-match`. `receipt` returns purchase order, quantity, ordered quantity, and description, through Vault role `ap-receipt-match`. `ap.pay` version 2 uses `invoice` and the tool `match_invoice`. `ap.receive` version 2 uses `receipt` and the tool `match_receipt`. A condition can name only a field that connector returns. The filter may name only the identifying fields.

`payable` follows the hit policy. `all` is the shipped policy, and for that policy the flag is true only when every condition in `when_all` holds. The policy screen draws that decision as a table and as a graph of fields, checks, and `payable`. For `ap.pay` the conditions are:

| Order | Check | Reason when it fails |
|-------|--------|----------------------|
| 1 | Vendor status is `approved` | vendor is not approved |
| 2 | A purchase order is present | invoice has no purchase order |
| 3 | Amount is at most the purchase order's remaining balance | amount exceeds the remaining balance |

For `ap.receive` they are:

| Order | Check | Reason when it fails |
|-------|--------|----------------------|
| 1 | A purchase order is present | receipt has no purchase order |
| 2 | Quantity is at most the ordered quantity | quantity exceeds the ordered amount |

A condition is `eq`, `present`, `lte`, `gte`, `in`, or `expr` on one connector field. `eq`, `lte`, and `gte` compare that field with a value or with another field. `in` takes a list of values. `present` is true when the field is not empty. `expr` takes one expression. An expression can also be a cell in a decision table. It names connector fields and nothing else. It can combine checks with `and`, `or`, and `not`. A comparison is `==`, `!=`, `<`, `<=`, `>`, `>=`, or `in`. `in` takes a list of quoted values, as in `vendor_status in ["approved", "blocked"]`. `present(po_id)` is the same check as the `present` condition. Arithmetic is `+`, `-`, `*`, and `/`, so `amount <= po_remaining` is the same check as the `lte` condition. A comparison that is not numeric, or a division by zero, does not hold. A name that is not a field of the connector is refused when the file is checked. An expression that is not a comparison is refused the same way.

A rule has one decision. Hit policy `all` keeps `when_all` and has no table. `first`, `unique`, `collect`, and `any` keep `hit` and `table`, and omit `when_all`. A file that has both is refused.

| Hit policy | How `payable` is set |
|------------|----------------------|
| `all` | Every condition holds. Each one that fails adds its reason |
| `first` | The first row whose expressions all hold sets the flag. Later rows are ignored. No match uses the reason `no row matched` |
| `unique` | Exactly one row may match. Several matches use the reason `more than one row matched` |
| `collect` | At least one row matches, and every matching row is payable. The reasons come from the matching rows that are not payable |
| `any` | The matching rows agree. A disagreement uses the reason `rows disagree`. When they agree the row is not payable, each matching row contributes its reason |

A table row has `when`, a list of expressions that all have to hold, `payable`, and `reason`. The reason is required when `payable` is false. `ap.pay` and `ap.receive` stay on `all`. A table that pays an approved invoice and refuses a blocked vendor looks like this:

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

The same pay check as one `expr` condition, still under hit policy `all`, is `vendor_status == "approved" and present(po_id) and amount <= po_remaining`, with its own reason. The form draws either shape under the editor, so a reviewer reads the table and the graph. The graph is the connector fields, then the checks, then `payable`.

The clause in the file is a passage `search_policy` can return. The caller may name one rule. The gateway then uses that rule's word lists and checks that rule's corpus. When the caller does not name a rule, each published rule is tried. The words `invoice`, `pay`, `vendor`, and `purchase` select the pay clause. The words `receipt`, `goods`, `received`, and `delivery` select the receipt clause. The words `compensation`, `payroll`, `salary`, and `staff` select the decline, and a decline word on a consulted rule wins over a clause. The decline text is: "No accounts-payable passage is close enough. This corpus does not include payroll."

The invoice fixtures are 4411, 4412, and 4413. The receipt fixtures are 12, 13, and 14. The gateway runs every fixture at startup. A fixture whose `payable` or reasons disagree with the evaluator stops the process. A passage cannot set `payable`.

A second business rule on a connector the gateway already knows is another YAML file in `RULES_DIR`, with its own `tool` name, `record`, and `corpus`. The gateway adds that tool. The argument, the query, and the Vault role come from the connector. A `record` the gateway does not know stops the process at startup. A new kind of row needs a connector in the gateway and a Vault role that can read only the tables that query uses. The people and the agent who may call the tool, including who may exchange a token, are OpenFGA tuples. OpenFGA does not store invoice balances or receipt quantities.

## Who may call

The model has five types: `user`, `agent`, `group`, `tool`, and `corpus`. A person can call a tool by being a member of a group that is that tool's `allowed_group`. An agent can run a tool only with an `executor` tuple. A corpus works the same way: `reader_group` for people, `reader_agent` for the program. There is no direct "Alice may call match_invoice" tuple. Membership computes it.

`tool:console` is the OpenFGA object for the front door. The gateway asks it on `POST /oauth/token`, before any tool call. Four questions have to pass:

1. The person is a `member` of the group named on the assertion.
2. That group has `allowed_group` on `tool:console`.
3. The person is an `asker` on `tool:console`. OpenFGA computes that from the first two. There is no direct asker tuple.
4. The program has `executor` on `tool:console`.

Both names have to pass. A pass mints the two-minute on-behalf-of token. A fail returns HTTP 400. There is no tool token, no MCP call, and no model call. MCP, Postgres, and Vault never see the person's original token.

Entering is the first check. Each later call is checked again on its own object. The auditor may enter, because access has `allowed_group` on `tool:console`, and then is allowed only on `tool:decision-log`. The planner may enter, and has no `executor` tuple on a ledger tool. Bob stops at the door, because engineering has no `allowed_group` on `tool:console`. The notes bot stops at the door, because `agent:notes-bot` has no `executor` tuple there.

`python -m gateway install` writes these tuples and exits if a check comes back wrong.

| Tuple | Meaning |
|-------|---------|
| `user:alice` member `group:accounts-payable` | Alice is in accounts payable |
| `user:bob` member `group:engineering` | Bob is in engineering |
| `user:auditor` member `group:access` | The auditor is in access |
| `group:accounts-payable` allowed_group `tool:console` | Accounts payable may enter |
| `group:access` allowed_group `tool:console` | Access may enter |
| `agent:ap-agent` executor `tool:console` | The AP agent may enter |
| `agent:planner-agent` executor `tool:console` | The planner may enter. It has no executor tuple on a ledger tool |
| `group:accounts-payable` allowed_group `tool:search_policy` | Accounts payable may search the rule |
| `agent:ap-agent` executor `tool:search_policy` | The AP agent may run that search |
| `group:accounts-payable` allowed_group `tool:match_invoice` | Accounts payable may match an invoice |
| `agent:ap-agent` executor `tool:match_invoice` | The AP agent may run that match |
| `group:accounts-payable` allowed_group `tool:match_receipt` | Accounts payable may match a goods receipt |
| `agent:ap-agent` executor `tool:match_receipt` | The AP agent may run that match |
| `group:accounts-payable` allowed_group `tool:record_invoice` | Accounts payable may record an invoice |
| `agent:ap-agent` executor `tool:record_invoice` | The AP agent may run that insert |
| `group:access` allowed_group `tool:decision-log` | Access may read the decision log |
| `agent:ap-agent` executor `tool:decision-log` | The AP agent may run that read |
| `group:accounts-payable` reader_group `corpus:ap` | Accounts payable may read the accounts-payable corpus |
| `agent:ap-agent` reader_agent `corpus:ap` | The AP agent may read that corpus |

Nothing is written for `corpus:payroll`, for `group:engineering` on any tool, for `agent:notes-bot`, or for Alice on `tool:decision-log`. Those checks are denied because the relationship was never written. The reference checks that `install` runs include each of those denials.

The group string on the person's assertion has to be present. OpenFGA then looks up the person and the agent. Bob's group is engineering. He is not a member of a group on `tool:console`, so the exchange returns HTTP 400 and he receives no tool token.

## The policy process

`python -m gateway publish` is the configuration service on port 8789. It is its own process. The Rules tab is the product on that page. The person menu, the Users tab, the Tuples tab, and the Model tab are the lab, on the same port, and they are described with the rest of the lab below.

### The Rules tab

The controller drafts a rule and submits it. The auditor publishes that submitted draft. Publish reads the submitted copy. A draft that was only saved is refused. Send back returns it to a draft and leaves the published file as it was.

A published rule is `rules/<id>.yaml`. The fixtures run again before the file is kept. The version has to increase when the clause, the hit policy, the conditions, the decision table, the tool, the record, the corpus, the question, or the word lists change, because the audit line stores the rule id and the version together. When the fixtures pass, the gateway and the ask screen both reload the directory. A failure puts the previous file back. The process does not exit. The next question keeps using the previous rules. A new tool name loads with the rule and stays uncallable until the tuples name it. A publish also keeps the previous bytes and the new bytes under `history/` with a UTC timestamp. The image build copies `rules/<id>.yaml`, not `history/`. Drafts live in `policy/drafts/` and are not what a question reads.

## The tools

| Tool | Who may call it | What it returns |
|------|-----------------|-----------------|
| `search_policy` | Accounts payable, through the AP agent, with reader on `corpus:ap` | The clause, or the decline. `payroll_opened` is false. Vault is not called |
| `match_invoice` | Accounts payable, through the AP agent | One invoice row, `payable`, the reasons, the clause, `on_behalf_of`. The credential is revoked first |
| `match_receipt` | Accounts payable, through the AP agent | One goods-receipt row, `payable`, the reasons, the clause, `on_behalf_of`. The credential is revoked first |
| `record_invoice` | Accounts payable, through the AP agent | The stored invoice. `payable` is not evaluated. The credential is revoked first |
| `list_decisions` | The access group, through the AP agent | The gateway audit lines, without a lease id |

`search_policy` also checks `corpus:payroll`. If that reader were ever granted, the tool refuses to run. The memo contains the canary `compensation figures`. Startup reads the memo once to confirm the canary is there and that no rule text contains it. A question does not open the file.

There is no tool that creates a payment, changes a vendor, or reads a password.

## Configuration

The gateway process reads these variables. The lab compose file sets them. A customer sets the same names against their services.

| Variable | Plain meaning |
|----------|----------------|
| `VAULT_ADDR` | Where the gateway logs in for the database role |
| `FGA_API_URL` | Where OpenFGA answers checks. `install` on the lab host uses the published port, `http://127.0.0.1:8090`, unless this is set |
| `FGA_STORE_ID` | The store `install` created |
| `FGA_MODEL_ID` | The model written into that store |
| `PGHOST`, `PGPORT`, `PGDATABASE` | The ledger the minted role connects to. The username and password come from Vault for that one read |
| `IDP_JWT_SECRET` | The HMAC key for the person's assertion. The lab uses this key. Leave it unset when `IDP_ISSUER` is set. HMAC is refused on that path |
| `IDP_ISSUER` | The issuer of the person's token. Unset in the lab. The gateway checks issuer, audience, expiry, and signature |
| `IDP_JWKS_URL` | The issuer's JWKS or its discovery document. Unset, the gateway uses `{IDP_ISSUER}/.well-known/openid-configuration` and caches the keys |
| `IDP_AUDIENCE` | Audience required on the person's token. Unset, this is `GATEWAY_AUDIENCE` |
| `OBO_KEY_PATH` | The private key that signs the exchanged token. Unset, the first start writes `/opt/app/state/obo-private.pem`. `GET /oauth/jwks` publishes the public key. The tools accept only a token signed with this key |
| `WORKLOAD_ISSUER` | Issuer of a projected Kubernetes service-account token. Unset, only a SPIFFE JWT is accepted |
| `WORKLOAD_JWKS_URL` | JWKS, or a discovery document, for that issuer |
| `WORKLOAD_JWKS_PATH` | A JWKS file for that issuer, when the keys are not fetched |
| `SPIRE_SOCKET` | The workload API the process uses to fetch a JWT-SVID |
| `JWKS_PATH` | SPIRE's JWT public keys. The gateway uses them to verify the agent's workload JWT |
| `RULES_DIR` | The directory of YAML rules. The image default is `/opt/app/rules` |
| `AUDIT_PATH` | The decision log |
| `AUDIT_KEY_PATH` | The private key that signs each audit line. Unset, the first start writes `/opt/app/state/audit-private.pem`. `GET /audit/jwks` publishes the public key |
| `ROLE_PATH` | The operator's note of the last database role name |
| `PAYROLL_PATH` | The payroll memo, read at startup for the canary |
| `TRUST_DOMAIN` | `syndic.example` in the reference |
| `GATEWAY_AUDIENCE` | `pay-gateway`. The assertion and the agent's workload JWT use this audience |
| `RESOURCE_AUDIENCE` | `syndic`. The exchanged token and the tools require this audience |
| `VAULT_AUDIENCE` | `vault.syndic.example`. The gateway's own workload JWT uses this when it logs in |
| `GATEWAY_SPIFFE_ID` | `spiffe://syndic.example/workload/pay-gateway` |
| `VAULT_RECORD_ROLE` | Replaces the Vault role on the `record_invoice` write. Unset, the gateway uses `vault_role` in `connectors/invoice.yaml`, which is `ap-invoice-record`. The match roles live on the connectors: `ap-invoice-match` and `ap-receipt-match` |
| `BIND_DPOP` | On, the exchanged token is bound to the caller's DPoP key. Off, the token is a bearer token. Default lab is on. `./scripts/bind-dpop.sh on` or `off` writes the lab files |
| `GATEWAY_HTTP_URL` | Public URL callers use in the DPoP `htu` claim. Unset, the gateway uses the Host header |

`install` also reads `FGA_MODEL_PATH` and `FGA_ENV_FILE`. Unset, the model path is `model/authorization-model.json` beside the application, and the env file is `.state/fga.env`.

## The lab

The lab is one laptop running the reference questions. [Demo](./DEMO.md) is how to start it. The product sections above are the door. This section is what the laptop substitutes for the customer's own services.

The person menu on port 8789 chooses the controller, the directory editor, or the auditor. It is not a password. The controller and the directory editor have no row in `policy/users.yaml`. The directory editor adds a person, edits the tuples, and saves a model proposal. Publish of a person or a tuple list reads the submitted copy, the same way a rule publish does.

A published person is a row in `policy/users.yaml`, an id and a group, and a `member` tuple in the current store. The other tuples stay. The ask screen lists the file after it reloads. A browser tab lists the new person after a refresh. The record screen still records as Alice. Decisions still exchanges as the auditor. A group with no tool stops at the door, the way engineering does.

A published tuple list is the current OpenFGA store and `policy/tuples.yaml`. The reference checks run first on a throwaway store, `syndic-review`, which is then deleted. A check that comes back wrong leaves the live store and the files unchanged. A check that passes is what the next gateway call sees. The gateway does not cache that answer and does not restart. The member rows are also written to `policy/users.yaml`, so the ask screen and the store name the same people.

The model tab does not do that. Save proposal writes `model/proposed.json`. Check runs the reference checks on a throwaway store. Use on next start copies a passing proposal onto `model/authorization-model.json`. The running gateway keeps sending the model id it was created with. The staged file is what the next `install` uploads. The gateway process created after that install is the one that evaluates it. Restarting the gateway container does not read a new id from `.state/fga.env`.

The lab store is sqlite at `policy/openfga/datastore.db`. Restarting the OpenFGA container keeps it. Bootstrap deletes it and loads `policy/tuples.yaml` into a new store. Bootstrap does not rewrite `policy/users.yaml`. A file that a publish changes also keeps its previous bytes, and the new bytes, under `history/` with a UTC timestamp. The image build copies the stable path, not `history/`. The calls, the fields, and the files are in [Plain English](./PLAIN_ENGLISH.md).

| Lab piece | What it stands in for |
|------------|------------------------|
| HMAC identity provider, `IDP_JWT_SECRET` | Their identity provider |
| SPIRE attesting Unix uid 1001, 1002, 1003, and 1004, join token, trust domain `syndic.example` | Their workload identity and their trust domain. uid 1001 is the AP agent, uid 1003 is the gateway, uid 1002 is a notes bot that must be refused, uid 1004 is the planner agent that may enter and may not call a ledger tool |
| Dev Vault, root token `root`, published on host port 8211 | Their Vault. The lab's revoke policy is `sys/leases/revoke`, which is wider than a policy to ship |
| OpenFGA on sqlite at `policy/openfga/datastore.db`, published on host port 8090 | Their OpenFGA. `policy/tuples.yaml` is the copy the next bootstrap loads |
| Postgres 16 with invoices 4411–4413 and receipts 12–14. Bootstrap loads those rows again | Their ledger, when the tables match the connector. The record screen can insert more invoices on one run |
| `policy/users.yaml`, and the person menu on the policy page | Their directory, and a login that decides who may draft and who may publish |
| Users, Tuples, and Model tabs | That directory, and a model file staged for the next `install`. The Model tab does not change the model id the running gateway sends |
| `qwen2.5:7b` on the host | Their model. The ask screen calls it for the filter, then again for the sentence. The record screen calls it to fill in the invoice fields |
| `python -m gateway demo` | Their agent, for the demo. The page stays in the image. Ask, Record, Decisions, and Policy are tabs on that process. Policy is forwarded to the publish process |

Port 8211 is deliberately not 8200, so this lab can run beside another Vault. The compose project can run beside the ap-payables lab.

SPIRE 1.15.3, Vault 1.17.6, Postgres 16, OpenFGA 1.8.13, Python 3.12. The image version label is 0.4.0.

## Replacing the lab

A customer keeps the two product commands: the gateway, and the policy process for the Rules tab. Each row in the lab table is a service they already run, or a program they write. The gateway keeps the same calls. `conf/real/` is where those services are named. `conf/demo/` is the laptop those names replace. The variables in Configuration are the same list. `python -m gateway check --config` names the same services for the operator check; the file and the lab list it still runs are in [Check](./CHECK.md). Some replacements are those variables. A ledger whose tables differ, and a check of their identity provider's own signature, are changes in the gateway. A login on the policy process is a change there. This section says which is which.

**Their agent takes the demo page's calls.** The page stays in the image so the questions can be shown. Their program obtains a workload JWT and a person assertion, then calls `POST /oauth/token` with audience `syndic`. It calls the tools with the exchanged token and the same workload JWT. When `BIND_DPOP` is on, those two calls also send a DPoP proof, and `POST /mcp` uses `Authorization: DPoP`. When it is off, `POST /mcp` uses `Authorization: Bearer`. It calls their model with the question and the tool results. The exchanged token and the workload JWT stay in the agent. `policy/users.yaml` is the demo page's menu, so their agent does not read it. Their auditor's program calls `list_decisions`. The Decisions tab is the lab's copy of that call. Their SPIRE does not have to use uid 1001. The next paragraph is that proof.

**Their workload identity replaces the uid entries.** The gateway fetches its own JWT from `SPIRE_SOCKET` and verifies the agent's SPIFFE JWT with the keys at `JWKS_PATH`. The agent's subject has to be a SPIFFE ID in `TRUST_DOMAIN`. The lab registers that ID from a Unix uid. Their SPIRE agent registers the same kind of ID for their agent and for the gateway. Vault's login role allows `GATEWAY_SPIFFE_ID` at audience `VAULT_AUDIENCE`.

A projected Kubernetes service-account token is accepted beside that SPIFFE JWT. `WORKLOAD_ISSUER` is the cluster issuer. `WORKLOAD_JWKS_URL` or `WORKLOAD_JWKS_PATH` is its keys. The subject is `system:serviceaccount:<namespace>:<name>`, the audience is `GATEWAY_AUDIENCE`, and the signature is checked. HMAC and `alg: none` are refused. The OpenFGA agent is the service account name. The gateway's own login to Vault stays a SPIFFE JWT.

**Their Vault replaces the dev server.** `VAULT_ADDR` points at it. They create the database roles the connectors already name: `ap-invoice-match` and `ap-receipt-match` for the two reads, and `ap-invoice-record` for the insert, or the name in `VAULT_RECORD_ROLE`. A match role can select the tables that connector lists. The record role can insert one invoice and read vendors and purchase orders. Login is the gateway's workload JWT. The revoke policy covers the lease that login minted. The root token and host port 8211 stay on the laptop.

**Their ledger replaces the reference Postgres when the rows match the connector.** `PGHOST`, `PGPORT`, and `PGDATABASE` are that database. The invoice connector reads `invoices`, `vendors`, and `purchase_orders`. The receipt connector reads `receipts` and the purchase-order id and description. The caller still cannot send SQL. A schema that differs is a new file in `CONNECTORS_DIR` and a Vault role granted for that `SELECT`. The Rules tab then publishes a rule onto that connector. The tab does not add the query. The ask screen does not change.

**Their OpenFGA replaces the sqlite file.** `FGA_API_URL`, `FGA_STORE_ID`, and `FGA_MODEL_ID` name the store. The first load writes `model/authorization-model.json` and their tuples. `install` is that load. Their own tooling can write the same model and the same tuples, then set the two ids on the gateway. After that load, the gateway only calls check. A later model is a new model id on a gateway process that was started with that id. The Model tab copies a passing proposal onto `model/authorization-model.json` for the next install. Restarting the gateway does not read a new id.

**Their directory replaces the Users tab and the Tuples tab.** The store is the authority. The relations are `member`, `allowed_group`, `executor`, `reader_group`, and `reader_agent`. Their directory writes those tuples. The two tabs are the lab's editor for the same store. A publish from either tab runs the reference checks first, on a throwaway store, and those checks require Alice, Bob, the auditor, the AP agent, and the notes bot to keep the same allow and the same deny. A list that flips one of them is refused. Their directory does not go through that editor, so those five names are the lab's regression and the acceptance questions. They are not their production directory. The five types in the model stay: `user`, `agent`, `group`, `tool`, and `corpus`.

**Their identity provider replaces the shared HMAC.** [Contracts](./CONTRACTS.md) is that fitting. The agent obtains the person's token. The gateway verifies it. Login is not a gateway route. The lab still checks the person's assertion as HMAC-SHA256 with `IDP_JWT_SECRET`. That token needs `sub`, a non-empty `groups` list, audience `pay-gateway`, and `idtyp` `user`. A deployment sets `IDP_ISSUER`. The gateway then checks the issuer, the audience, the expiry, and the signature against the issuer's JWKS, which it caches and refreshes when a key id is unknown. `alg: none` is refused. HMAC is refused on that path, so `IDP_JWT_SECRET` stays unset. `sub` is the person id the directory uses. The group list has to be on the token. `idtyp` `app` is refused. OpenFGA still decides the tool from the person id and the agent. When `ASK_OIDC_ISSUER` is set, the lab Ask page sends the person to that issuer, keeps the access token, and presents it to the gateway.

**Their login replaces the person menu.** The menu on port 8787 chooses the clerk, Bob, the controller, the directory editor, or the auditor, and it creates no password. Their identity provider, in front of the policy process, is that choice. A controller may draft and submit. An auditor may publish a submitted rule and may read the decision log. A directory editor may publish users, tuples, and a model proposal. The Rules tab, the fixtures, the version, and the reload stay. The Users, Tuples, and Model tabs leave once the directory and the model pipeline are theirs. That login is not in this image. It is in [Syndic fittings](https://github.com/marifort/syndic-fittings). Until a deployment puts that login in front of Rules, the menu is how the lab chooses the editor, and each person sees only their own screens.

**The gateway signs its own audit write.** [Contracts](./CONTRACTS.md) is the write this image already does. The gateway appends one JSON line to `AUDIT_PATH` for each decision. The line is signed, and it holds a hash of the line before it. `GET /audit/jwks` is the public key. Where a copy of the log goes is the customer's choice. The usual fitting is to ship each line to a store that only appends. [Syndic fittings](https://github.com/marifort/syndic-fittings) tails that file and can sign a second copy.

**Their model replaces Ollama.** The gateway never calls a model. Their agent asks the model for the `where` list, sends that list to the tool, and asks the model for the sentence after `payable` is set. On a record, the model sees the sentence and the `record_invoice` tool, and it still does not see the token or the workload JWT. It does not write the insert.

When the lab is gone, what runs is the gateway, the policy process, their identity provider, their workload identity, their Vault, their OpenFGA, their ledger, and their agent. The reference invoices, the payroll memo, and the names Alice, Bob, and the auditor stay the acceptance questions in [Use cases](./USE_CASES.md).
