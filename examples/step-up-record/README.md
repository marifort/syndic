# Step-up binding example

Runs on top of the lab stack. It turns on `BIND_STEP_UP=1` and starts a mock step-up issuer, then restores `conf/demo/gateway.env` on exit.

```bash
./scripts/bootstrap.sh
./examples/step-up-record/run.sh
```

**Expect:** `RESULT allow invoice recorded with step-up`, then `RESULT refused approve without step-up ok`, then `RESULT refused step-up for another person or approval ok`, then `PASS`.

The mock signs a short-lived token that binds `sub`, `approval_id`, `acr: step-up`, and `amr` containing `mfa`. The gateway checks that token on `record_invoice` when `approval_id` is present. This is a lab stamp with a shared secret. It is not Entra step-up, and it is not a person sitting at a second device.

Default bootstrap leaves step-up binding off.

The Record screen does not send a step-up stamp, and the hop list under a write does not grow a new step. The script prints the `RESULT` lines. The lasting record is `.state/audit.jsonl`: a `record_invoice` allow whose hops include `step-up`, then blocks `step-up token is required`, `step-up token does not name this person`, and `step-up token does not bind this approval`. The pending write before each Approve has no `step-up` hop. The long account of that file is [Plain English](../../docs/PLAIN_ENGLISH.md#where-the-trace-is-besides-the-scripts).

`syndic-mock-stepup-1` runs only while this script is running. Bootstrap does not start it. After `PASS`, the script restores `conf/demo/gateway.env`, removes that container, and restarts the gateway. That is why `docker compose ps` does not list `syndic-mock-stepup-1` after the run. The long account is [Plain English](../../docs/PLAIN_ENGLISH.md#optional-binding-dpop-on-a-read-and-a-step-up-stamp-on-a-write).
