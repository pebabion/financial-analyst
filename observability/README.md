# Shipping logs to Grafana Cloud

Optional. The application runs fine without any of this; nothing here starts
unless you ask for it.

**Status: unverified.** These files were written without Grafana Cloud
credentials, so the pipeline has never actually run. Expect to adjust on first
contact — treat the steps below as a first attempt, not a proven recipe.

## What it does

A [Grafana Alloy](https://grafana.com/docs/alloy/) container discovers the other
containers, tails their logs, and pushes them to Grafana Cloud's hosted Loki.
Nothing is stored on the VPS beyond Docker's own rotated files, so this costs
about 60MB of RAM and no disk.

The backend, maintenance worker, and agent all emit JSON with the same field
names (`timestamp` / `level` / `logger` / `event`), so one parsing stage covers
all three. `level` is promoted to a Loki label; everything else stays in the log
line, because high-cardinality labels are what make Loki slow and expensive.
Caddy and Postgres log plain text and pass through unparsed.

## Before you enable it

**The Docker socket is the tradeoff.** Alloy discovers containers through
`/var/run/docker.sock`, and mounting that socket grants full Docker API access,
which is root-equivalent on the host. The `:ro` flag prevents writes to the
socket *file*, not the API calls made through it — it is not a real control.

For a single-operator personal deployment running a first-party Grafana binary
this is a normal and defensible tradeoff, but it is a genuine widening of the
blast radius on a machine holding financial data. If you would rather not, the
alternative is tailing `/var/lib/docker/containers/*/*-json.log` read-only with
`loki.source.file`, which avoids the socket entirely at the cost of losing
container-name labels (the path only gives you a container id).

**Your logs leave the box.** They contain Clerk user ids and Stripe account ids
— pseudonymous identifiers, not balances or transaction descriptions, which are
deliberately never logged. Still worth a conscious decision.

## Setup

1. Create a free Grafana Cloud account and stack.
2. From the stack's Loki details, collect the push URL, the numeric user id, and
   an access policy token with `logs:write`.
3. Add all three to the server's `.env`:

   ```
   GRAFANA_LOKI_URL=https://logs-prod-XXX.grafana.net/loki/api/v1/push
   GRAFANA_LOKI_USER=123456
   GRAFANA_CLOUD_TOKEN=glc_...
   ```

4. Start it from the project root:

   ```bash
   docker compose -f docker-compose.yml -f observability/docker-compose.alloy.yml up -d alloy
   ```

5. Check it started cleanly, then look for logs arriving in Grafana:

   ```bash
   docker compose logs alloy --tail 50
   ```

   In Grafana, `{app="financier"}` should return lines, and
   `{app="financier", container="financial-analyst-backend-1"} | json` should
   show parsed fields.

## Operating it

- It is not in the default stack, so `docker compose up -d` and the deploy
  workflow will not start or restart it. Bring it back up with the same
  two-file command after a deploy.
- Capped at 256MB. If it is killed repeatedly, that is the cap doing its job —
  investigate rather than raise it, since the alternative is Alloy competing
  with Postgres for memory.
- To stop shipping: `docker compose ... stop alloy`. The application is
  unaffected.
