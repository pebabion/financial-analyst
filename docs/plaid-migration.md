# Stripe Financial Connections → Plaid

Research date: September 15, 2026. Repository baseline: `main` at `d177121`.
Updated December 4, 2026 with the decisions below.

## Status and decisions (December 4, 2026)

- Plaid access: the free Trial with Production keys (10 real Items, ever;
  removing one does not return it). Develop against Sandbox; keep Production
  Items for final checks. The full Production request (plan, business
  verification, security questionnaire) must be submitted before launch.
- No one uses the app yet, so this is a **clean replacement**. Stripe was
  removed first and its bank data wiped (migration `13f4c84b4ba0`). No
  Stripe-to-Plaid account mapping, history merge, or coexistence. The
  sections below on preserving Stripe data no longer apply.
- Web first. iOS keeps reading data and moves to Plaid LinkKit afterwards.
- Approved products are not yet confirmed; plan for Transactions only.
- Downgrade/dormancy policy is still open (needed before the refresh step).
- Step 1 (backend foundation: storage, client, Link token, exchange, Item
  removal) is implemented. Next: sync and webhooks, then the web Link UI.

## Scope and recommendation

Replace bank linking and bank-data ingestion with Plaid. The application uses
Clerk Billing for its Pro entitlements; those entitlements still govern bank
linking and paid refreshes. The current banking integration lives in
`backend/app/services/stripe_*.py`, `backend/app/api/stripe_*.py`, and
`frontend/src/hooks/useStripeLink.ts`.

Proposed starting scope: US personal-finance accounts, Transactions, cached
balances, and optional paid refreshes. Confirm target banks and countries before
production rollout. Investment history or detailed loan data would require a
separate product assessment.

## Plaid account and launch requirements

- Obtain a Plaid Dashboard account, client ID, and environment-specific secret.
  Use Sandbox for development. Link tokens are created server-side; the browser
  receives a short-lived Link token, then sends the successful Link public token
  back for server-side exchange. Store the resulting access token and Item ID
  against the authenticated user. An Item represents a bank login and may contain
  several accounts. [Transactions integration](https://plaid.com/docs/transactions/add-to-app/)
- Request the necessary production products and complete the Dashboard's
  institution registration requirements. Paid US/Canada integrations may need
  application/company information, the MSA, and the security questionnaire.
  Trial plans have an exception to the registration process until upgrade.
  OAuth support is necessary for US bank coverage. Plaid currently says an LEI
  is not enforced. [OAuth requirements](https://plaid.com/docs/link/oauth/)
- Use the personalized Dashboard Launch Center for current launch tasks. The
  old public checklist explicitly says it is no longer updated. Include the
  appropriate privacy notice and consent in onboarding.
  [Launch checklist and Launch Center link](https://plaid.com/docs/launch-checklist/)
- Eligible new US/Canada teams can use a free Trial with a lifetime allowance of
  10 Production Items; deleting one does not replenish that allowance. Exact
  paid prices are shown through the production application or sales, rather
  than the API docs. [Plans and pricing](https://plaid.com/docs/account/billing/)

Account access, product approvals, contractual prices, and institution coverage
have not been verified in this project's Plaid Dashboard.

## Integration changes

| Area | Proposed implementation |
| --- | --- |
| Link | Replace Stripe.js with Plaid Link. Add authenticated create-token and completion endpoints, preserving the Pro check. Bind a server-side Link attempt to its user and intended connection. |
| OAuth | Add an allowlisted callback route that can resume Link after mobile redirects. Preserve the original Link token and session intent; handle expired tokens and cancellation. |
| Storage | Add a backend-only Plaid Item record with enrollment association, environment, encrypted access token, sync cursor, error state, and refresh timestamps. Keep secrets out of API responses, logs, and the agent's SQL grants. |
| Account identity | Retain stable application account IDs and map Plaid account IDs through provider records. Keep provider/environment identity explicit during any coexistence with Stripe. |
| Transactions | Implement Item-level cursor sync with additions, modifications, removals, pagination, retries, and atomic persistence. |
| Webhooks | Add a verified Plaid endpoint and durable processing with retries and per-Item serialization. Webhooks indicate changes; the worker fetches the data. |
| Recovery | Use Plaid Link update mode for repairable connections; expose reconnect or reauthorization state in the existing connections UI. |
| Refresh | Replace per-Stripe-account operations with Item-scoped calls and preserve the existing claim-before-call cost guards. |
| Maintenance | Replace Stripe subscription reconciliation only after choosing a Plaid downgrade and dormancy policy. |

For mobile redirect recovery, Plaid requires a registered redirect URI and Link
reinitialization where applicable. Production redirect URIs use HTTPS; Sandbox
allows HTTP localhost. [OAuth implementation](https://plaid.com/docs/link/oauth/)

### Transactions and balances

Initialize Link with `products: ["transactions"]`. Choose historical coverage
explicitly: the default is 90 days and the maximum initial request is 730 days,
subject to available bank history. Start `/transactions/sync` after token
exchange, even if its first result is empty, to activate sync notifications.
Persist the cursor only with a successful complete update. Automatic updates
normally occur one to four times daily; on-demand `/transactions/refresh` needs
the Transactions Refresh add-on. [Transactions overview](https://plaid.com/docs/transactions/)

Process every page through `has_more=false`. On
`TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION`, restart from the original cursor.
Stage changes and commit data plus cursor together so retries cannot lose
transactions. [Sync implementation](https://plaid.com/docs/transactions/add-to-app/)

Plaid amounts use currency units and positive values for money leaving an
account. Our app uses negative spending, so ingestion must negate Plaid amounts
using decimal arithmetic, with no division by 100. Handle nullable metadata and
pending-to-posted replacements explicitly. Normalize categories to the app's
existing display conventions. [Transactions schema](https://plaid.com/docs/api/products/transactions/)

Use `/accounts/get` for cached balances. `/accounts/balance/get` provides real-time
balances for personal-finance use and incurs a charge per successful request.
Do not put `balance` in Link's products array. Dashboard page loads should
continue reading the local database. Record freshness accurately: fetching a
cached balance does not mean the bank was queried at that moment.
[Balance guide](https://plaid.com/docs/balance/)

The agent currently describes all refresh results as asynchronous. Keep that
wording accurate for Transactions; represent balance success separately if
using Plaid's synchronous real-time balance endpoint.

### Webhooks and connection recovery

Our implementation should require Plaid signature verification, although Plaid
describes it as optional: validate the `Plaid-Verification` JWT with ES256 and
Plaid's key endpoint, enforce the five-minute age check, and compare its body
hash with the raw request bytes. Test missing/invalid signatures, modified
bodies, expired timestamps, and key rotation.
[Webhook verification](https://plaid.com/docs/api/webhooks/webhook-verification/)

Process `SYNC_UPDATES_AVAILABLE` and relevant Item error, consent expiration,
and revocation events. Treat duplicate deliveries idempotently. Enqueue work
durably before acknowledging; retain a reconciliation path for missed events.
Late events for retired connections must not revive them or overwrite current
provider data.

Update mode preserves the Item access token and does not repeat public-token
exchange. Repairing an existing Plaid Item is a different path from initially
linking a former Stripe connection. [Update mode](https://plaid.com/docs/link/update-mode/)

## Product decision: stopping ongoing charges

The existing `stripe_subscriptions.py` reversibly unsubscribes free and dormant
users. Plaid's standard Transactions subscription continues even without API
calls or while the Item is in an error state. Stopping it requires removing the
Item; there is no documented reversible subscription pause. Monthly fees are
not prorated. [Subscription billing](https://plaid.com/docs/account/billing/)

Choose the desired app behavior before replacing the maintenance policy:

1. Remove Plaid Items after downgrade or an agreed grace period, retain permitted
   local history, and require Link again when the user returns.
2. Retain Items and budget for ongoing charges while users are free or inactive.

Provider removal needs durable retries; a failed API call must not silently
leave an indefinitely billed connection. User-requested deletion also needs a
clear local data-retention policy.

## Existing Stripe data and rollout

Until the data policy is confirmed, preserve existing rows and migration history.
Plan for users to authorize Plaid through Link. A provider-assisted transfer has
not been established; do not assume Stripe IDs or authorizations are reusable.

For a history-preserving migration, explicitly map the user's selected old
accounts to new Plaid accounts. Last-four digits alone are insufficient. Specify
how overlapping transaction history is reconciled before combining feeds; do
not silently double-count or delete ambiguous matches. Retire Stripe connections
and their recurring charges only after the replacement is verified.

Proposed reviewable sequence:

1. Add isolated backend Plaid storage, client, Link sessions, and sandbox tests.
2. Add sync, webhook verification, recovery, and durable provider cleanup.
3. Add frontend Link/OAuth flows and connection status, following
   `docs/design-system.md`.
4. Integrate refresh and the selected entitlement/dormancy policy. The current
   auth module directly invokes Stripe reconciliation; treat that change as a
   separate security PR under this repository's merge guardrails.
5. Exercise migration against legacy-shaped rows; switch new links to Plaid,
   validate a real authorized connection, then retire Stripe implementation
   and deployment configuration.

Changes to the listed security files, including auth, RLS, and Docker Compose,
must have their own PR and explicit human review before merge. No merge or
deployment is part of this requirements pass.

## Acceptance checks

- Cross-user Link completion, reconnect, and Item access are rejected.
- The agent role cannot read Plaid access tokens or credentials.
- Multiple accounts under one Item generate one guarded refresh operation.
- Sync survives empty initialization, multiple pages, concurrent deliveries,
  interrupted commits, mutation errors, modified rows, and removals.
- Spending/income/refund signs, decimal amounts, missing balances, and category
  fallback behavior agree with the existing dashboard and agent.
- OAuth resumes after a full-page redirect; cancellation and update mode work.
- Refresh reports cached versus fresh data correctly and respects cost limits.
- Downgrades, dormant users, deletions, and failed removal retries follow the
  selected billing policy.
- Legacy accounts remain visible and isolated; migration does not double-count
  history or let late Stripe webhooks overwrite Plaid data.
- Run relevant backend/frontend/agent checks and real Plaid Sandbox flows before
  production. Record production approval and target-bank verification separately.

## Open inputs

- Existing Stripe data: preserve history or explicitly reset test data?
- Plaid access: no account, Sandbox, Trial, or approved paid Production?
- Downgrade/dormancy policy: remove and relink, or continue paying for Items?
