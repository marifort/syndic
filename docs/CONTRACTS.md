# The two contracts

The gateway has two doors a deployment fits without changing the call. One names the person. The other writes the decision down. Both are environment and a file. There is no adapter and no plugin.

[Product](./PRODUCT.md#replacing-the-lab) is how a customer's identity provider and audit store take the lab's place. [Plain English](./PLAIN_ENGLISH.md) is the call itself.

## The person's token

The agent sends the person's token as `subject_token` on `POST /oauth/token`. The gateway reads that token in `read_subject_token`. The result is the person id and the groups, or a refusal. OpenFGA still decides the tool from that person and the program.

The lab signs the token with `IDP_JWT_SECRET`. The token needs `sub`, a non-empty `groups` list, audience `pay-gateway` unless `IDP_AUDIENCE` is set, and `idtyp` `user`. `sub` is 1 to 64 characters from letters, digits, `.`, `_`, and `-`.

A deployment sets `IDP_ISSUER` and leaves `IDP_JWT_SECRET` unset. The gateway then checks the issuer, the audience, the expiry, and the signature against the issuer's keys. `IDP_JWKS_URL` is the JWKS or the discovery document. Unset, the gateway reads `{IDP_ISSUER}/.well-known/openid-configuration`. An unknown key id is fetched once. `alg: none` is refused. HMAC is refused on that path. `idtyp` `app` is refused. A verified issuer token with no `idtyp` is a person when `sub` and `groups` are present. A `groups` claim that is one string is read as a list of one.

A token the gateway has already signed cannot be presented again as the person's assertion. The process cannot start unless `IDP_JWT_SECRET` or `IDP_ISSUER` is set. `python -m gateway check` refuses to pass when both are set.

On 19 Dec 2026 this laptop exchanged one Microsoft Entra access token against that contract. The gateway accepted the issuer, and a lab HMAC token was refused while the issuer was set. Okta has not been the issuer under test. The first run against a customer's keys is still the pilot.

## The audit line

Every allowed tool call, and every refusal, appends one JSON line to `AUDIT_PATH`. Unset, that path is `/opt/app/state/audit.jsonl`. The write is `audit()` in the gateway. The line is plain JSON. Nothing in this image signs a line, and no line holds a hash of the line before it.

`list_decisions` reads that file and drops `lease_id` if an error line recorded one. The auditor's source is the gateway file.

Shipping a copy, and signing that copy, is outside this image. [Syndic fittings](https://github.com/marifort/syndic-fittings) reads `AUDIT_PATH` and writes a signed copy somewhere else. The gateway file stays the record the tools return. Until a line is signed, a person who can write the file can change it.
