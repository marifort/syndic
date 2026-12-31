# The two contracts

The gateway has two doors a deployment fits without changing the call. One names the person. The other writes the decision down. Both are environment and a file. There is no adapter and no plugin.

[Product](./PRODUCT.md#replacing-the-lab) is how a customer's identity provider and audit store take the lab's place. [Plain English](./PLAIN_ENGLISH.md) is the call itself.

## The person's token

The agent obtains the person's token. The lab Ask page signs a lab HMAC token, or, when `ASK_OIDC_ISSUER` is set, it sends the person to the issuer and keeps the access token. The gateway does not run that login. The agent sends the person's token as `subject_token` on `POST /oauth/token`, together with its own workload token as `actor_token`. That call is an OAuth 2.0 Token Exchange, RFC 8693: two proofs in, one new token out. The gateway reads the person's token in `read_subject_token`. The result is the person id and the groups, or a refusal. OpenFGA then decides `tool:console` from that person and the program. The person has to be an `asker`, and the program has to be an `executor`. A pass issues a two-minute token whose `sub` is the person and whose `act` is the program. A later tool call is checked again on that tool's own name. The person's original token is not forwarded to MCP, Postgres, or Vault. `BIND_DPOP` selects the bound version of that exchanged token. On, the caller sends a DPoP proof at exchange and on each `POST /mcp`, and the token carries `cnf.jkt`. Off, the token is a bearer token. Default lab sets `BIND_DPOP=1`. `./scripts/bind-dpop.sh on` or `off` writes the lab files. [Plain English](./PLAIN_ENGLISH.md#rfc-8693-the-token-exchange) is the same exchange in the call.

The lab signs the token with `IDP_JWT_SECRET`. The token needs `sub`, a non-empty `groups` list, audience `pay-gateway` unless `IDP_AUDIENCE` is set, and `idtyp` `user`. `sub` is 1 to 64 characters from letters, digits, `.`, `_`, and `-`.

A deployment sets `IDP_ISSUER` and leaves `IDP_JWT_SECRET` unset. The gateway then checks the issuer, the audience, the expiry, and the signature against the issuer's keys. `IDP_JWKS_URL` is the JWKS or the discovery document. Unset, the gateway reads `{IDP_ISSUER}/.well-known/openid-configuration`. An unknown key id is fetched once. `alg: none` is refused. HMAC is refused on that path. `idtyp` `app` is refused. A verified issuer token with no `idtyp` is a person when `sub` and `groups` are present. A `groups` claim that is one string is read as a list of one.

A token the gateway has already signed cannot be presented again as the person's assertion. A second program may present that exchanged token as `subject_token` together with its own workload token. The gateway then issues a new token whose `sub` is still the person and whose `act` nests the prior actor. The chain may have two hops. A third hop is refused. The same actor cannot hop again. Each exchanged token carries a `jti`.

A write tool does not insert on the first call. The first call returns `pending` and an `approval_id` bound to the person, the actor, the tool, the field digest, and the `jti`. The approval lasts 120 seconds and is kept at `APPROVAL_PATH`, which defaults to `/opt/app/state/approvals.json`. The second call must present that approval. Deny, expiry, a changed field, a different token, or a reused approval refuses the write and does not mint a Vault role. After a successful write, the same `jti` is recorded at `WRITE_JTI_PATH`, which defaults to `/opt/app/state/used_writes.json`, and a later presentation is `this write token was already used`. Reads may reuse the two-minute token. The ten tests that name these refusals are in [The new checks](./SECURITY_OVERVIEW.md#the-new-checks).

The process cannot start unless `IDP_JWT_SECRET` or `IDP_ISSUER` is set. `python -m gateway check` refuses to pass when both are set.

On 19 Dec 2026 this laptop exchanged one Microsoft Entra access token against that contract. The gateway accepted the issuer, and a lab HMAC token was refused while the issuer was set. On 20 Dec 2026 this laptop exchanged one Okta access token against that same contract. The gateway accepted the issuer, OpenFGA allowed the call, and invoice 4411 came back payable. While that issuer was set, a lab HMAC token was refused. The first run against a customer's keys is still the pilot.

## The audit line

Every allowed tool call, and every refusal, appends one JSON line to `AUDIT_PATH`. Unset, that path is `/opt/app/state/audit.jsonl`. The write is `audit()` in the gateway. The line is signed with the key at `AUDIT_KEY_PATH`. Unset, the first start writes `/opt/app/state/audit-private.pem`. `GET /audit/jwks` is the public key, `kid` `syndic-audit`, `alg` `RS256`. Each signed line holds `prev`, the SHA-256 of the line before it. A changed line fails the signature or the hash chain.

`list_decisions` reads that file and drops `lease_id` if an error line recorded one. The auditor's source is the gateway file.

Shipping a copy is outside this image. [Syndic fittings](https://github.com/marifort/syndic-fittings) reads `AUDIT_PATH` and can write a second signed copy somewhere else. The gateway file stays the record the tools return.
