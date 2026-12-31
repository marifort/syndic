# DPoP binding example

Runs on top of the lab stack. Default bootstrap already sets `BIND_DPOP=1` and `GATEWAY_HTTP_URL=http://gateway:9090`. Ask and Record send a DPoP proof. If binding is off, run `./scripts/bind-dpop.sh on` first.

```bash
./scripts/bootstrap.sh
./examples/dpop-mcp/run.sh
```

**Expect:** `RESULT allow Pay invoice 4411 DPoP bound`, then `RESULT refused exchange without DPoP ok`, then `RESULT refused mcp with a different DPoP key ok`, then `PASS`.

The client lives in this folder. The web container runs it with the AP agent's SPIFFE JWT. The gateway still requires `X-Workload-SVID` on `POST /mcp`. DPoP binds the exchanged token to a private key that never leaves the client. A proof signed by a different key is refused, because the thumbprint has to match `cnf.jkt`. A copied token without that key does not open `POST /mcp`.

`./scripts/review/all.sh` turns binding on, then runs this example after the lab Ask. The two versions of the lab token are in [Demo](../../docs/DEMO.md#two-versions-dpop-on-and-off).

The Ask screen sends a DPoP proof, and the hop list under a question grows a `dpop` step at exchange. The script prints the `RESULT` lines. The lasting record is `.state/audit.jsonl`: a `console` block `DPoP proof is required` with hop `dpop`, and a block `DPoP proof key does not match the token`. The successful `match_invoice` allow has no `dpop` hop. Binding stays on after `PASS`. If malware sits inside the agent process, it can still use the private key that process holds. The long account is [Plain English](../../docs/PLAIN_ENGLISH.md#where-the-trace-is-besides-the-scripts).
