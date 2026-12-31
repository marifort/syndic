# DPoP binding example

Runs on top of the lab stack. It turns on `BIND_DPOP=1` and `GATEWAY_HTTP_URL` for the gateway only for the duration of the script, then restores the previous `conf/demo/gateway.env`.

```bash
./scripts/bootstrap.sh
./examples/dpop-mcp/run.sh
```

**Expect:** `RESULT allow Pay invoice 4411 DPoP bound`, then `RESULT refused exchange without DPoP ok`, then `RESULT refused mcp with a different DPoP key ok`, then `PASS`.

The client lives in this folder. The web container runs it with the AP agent's SPIFFE JWT. The gateway still requires `X-Workload-SVID` on `POST /mcp`. DPoP binds the exchanged token to a private key that never leaves the client. A proof signed by a different key is refused, because the thumbprint has to match `cnf.jkt`.

This example is not part of `./scripts/review/all.sh`. Default bootstrap leaves `BIND_DPOP` unset.

The Ask screen does not send a DPoP proof, and the hop list under a question does not grow a new step. The script prints the `RESULT` lines. The lasting record is `.state/audit.jsonl`: a `console` block `DPoP proof is required` with hop `dpop`, and a block `DPoP proof key does not match the token`. The successful `match_invoice` allow has no `dpop` hop. After `PASS`, the script restores `conf/demo/gateway.env` and restarts the gateway. The next Ask is a bearer call again. The long account is [Plain English](../../docs/PLAIN_ENGLISH.md#where-the-trace-is-besides-the-scripts).
