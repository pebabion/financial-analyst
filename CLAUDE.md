# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

**Full stack development:**
```bash
just dev          # Start everything (db, migrations, backend, agent, frontend)
just check        # Lint + typecheck + test (all)
```

**Backend (Python/FastAPI):**
```bash
just backend-dev              # Uvicorn on port 8000 with reload
just backend-worker           # Paid-provider maintenance worker
just backend-test             # pytest (80% coverage required)
just backend-lint             # Ruff check
just backend-lint-fix         # Ruff auto-fix
just backend-migrate          # alembic upgrade head
just backend-migration "msg"  # Create new Alembic migration
```

**Frontend (React/Vite):**
```bash
just frontend-dev        # Vite dev server on port 5173
just frontend-test       # Vitest
just frontend-lint       # Biome check
just frontend-lint-fix   # Biome auto-fix
just frontend-typecheck  # tsc --noEmit
just frontend-e2e        # Playwright
```

**Agent (LangGraph Server):**
```bash
just agent-dev       # langgraph dev on port 2024 (finance chat agent)
just agent-test      # pytest (80% coverage required)
just agent-lint      # Ruff check + format check
just agent-lint-fix  # Ruff auto-fix
```

**iOS (Swift):**
```bash
just ios-build   # Build ios/FinancierKit (Command Line Tools are sufficient)
just ios-test    # swift test (needs full Xcode — CLT lacks swift-testing/XCTest)
```

**Database & Redis:**
```bash
just db-start / db-stop / db-status / db-reset
just redis-start / redis-stop / redis-status / redis-reset
```

Run a single backend test: `cd backend && .venv/bin/pytest tests/test_file.py::test_name`
Run a single agent test: `cd agent && .venv/bin/pytest tests/test_file.py::test_name`
Run a single frontend test: `cd frontend && pnpm vitest run src/path/to/file.test.ts`

## Pre-commit Hooks

Git hooks live in `.githooks/`. Set them up with:
```bash
git config core.hooksPath .githooks
```
The pre-commit hook runs biome (frontend) and ruff (backend + agent) on staged files.


## Merge guardrails

- PRs touching the security surface — `agent/agent_graph/auth.py`, `backend/app/core/rls.py`, `backend/app/core/auth.py`, `Caddyfile`, or `docker-compose.yml` — must **not** be auto-merged; they require explicit human review pre-merge, even when CI is green. Keep such changes in their own PR, never riding along with a feature.
- When adding a metadata key, filter, or column that scopes queries: ask "how does this behave against resources created **before** this change?" (the #70 lesson — new filter keys don't exist on old data). Add a legacy-shape test when the answer isn't "unaffected".
- `Agent Platform E2E` (CI) runs the real LangGraph server with the real auth handlers (`langgraph.e2e.json`, stub authenticator) — thread lifecycle, owner isolation, and search-visibility regressions live there, not in unit tests.
- Write path and read path must be tested against **each other**, never against private fixtures (the 2026-07 prod-500 lesson: sync wrote NULLs a response schema required). When touching a model, schema, or sync service: `backend/tests/test_write_read_seam.py` runs the Plaid exchange and GET together (extend it with every new write path, e.g. sync), `test_schema_model_drift.py` locks schemas↔columns, `test_migrations.py` locks migrations↔models — extend them, and keep test-factory rows shaped like real sync output. Wire schemas are drift-locked to both clients via `just client-fixtures` (iOS Swift decode + frontend TS `satisfies`, both CI-gated).

## Architecture

Full-stack financial dashboard over read-only bank data. **The bank-data provider is being replaced:** Stripe Financial Connections was removed on 2026-12-04 (bank data wiped; nobody used the app yet) and Plaid is being built in its place (`docs/plaid-migration.md`). The web app links banks with Plaid Link (`frontend/src/hooks/useBankLink.ts`; banks that sign in on their own site return to `/plaid/oauth`, which must match `PLAID_REDIRECT_URI`). Transactions arrive by sync (see **Plaid** below). Not built yet: update mode (re-auth for `needs_attention`), the iOS link flow, and the dormancy policy for lapsed subscriptions.

**Backend** (`backend/app/`): FastAPI app on port 8000. All routes are under `/api`.
- `core/config.py` — Pydantic Settings, reads `.env` from project root. DB and Redis URLs auto-detected from `.db_url`/`.redis_url` files written by pgserver/redis scripts.
- `core/auth.py` — Extracts Clerk user ID (`sub` claim) from JWT Bearer token. No signature verification yet (TODO).
- `api/` — Route modules (health, banking, users, connections, internal). Each defines its own `APIRouter`. (Chat is NOT here — it lives in the separate `agent/` service.)
- `models/banking.py` — SQLAlchemy models: Enrollment, Account, Balance, Transaction. An Enrollment is one bank connection; Account has FK to Enrollment. `ProviderAccount` maps the provider's account id to our stable `Account.id`.
- **Plaid** (`docs/plaid-migration.md`; built in steps). `core/plaid.py` builds per-environment clients (new links use `PLAID_ENV`; each `plaid_items` row keeps the environment it was made in, so no Sandbox token ever reaches Production) and Fernet-encrypts Item access tokens (`PLAID_TOKEN_ENCRYPTION_KEYS`, comma-separated to rotate). `api/plaid.py` + `services/plaid_link.py`: `POST /api/plaid/link-token` issues a Link token (only its SHA-256 is stored, in `plaid_link_sessions`, binding the attempt to its user); `POST /api/plaid/exchange` takes the public token *with* that Link token and creates the Enrollment, `PlaidItem`, accounts, and cached balances. Both need Pro/trial (`core/authorization.require_link_entitlement`). **An Item is billed monthly until removed, so a token is never dropped:** it is persisted before anything else can fail, a failed persist removes the Item at Plaid on the spot, disconnect removes the Item, and the worker retries failed removals. `services/plaid_accounts.py` maps Plaid data onto the app's conventions once (`cash`/`credit`/`investment`/`other`; liabilities negative; card `available` NULL; currency units, never /100). `plaid_items`/`plaid_link_sessions` are never granted to `chat_readonly`. **Sync:** `services/plaid_sync.py` pulls `/transactions/sync` from the cursor on `plaid_items` and saves rows and cursor in one commit; amounts are negated to the app's money-in-positive sign; one sync per Item at a time (row lock, `skip_locked`). It runs after exchange, on Plaid's `SYNC_UPDATES_AVAILABLE` webhook, and daily in the worker. **Webhooks:** `POST /api/plaid/webhook` is public (no Clerk token); the `Plaid-Verification` ES256 JWT is its only authentication — key fetched from Plaid by `kid`, `iat` under 5 minutes, body SHA-256 must match (`services/plaid_webhooks.py`). Webhooks only signal: they trigger a sync or flag the connection `needs_attention` (provider links `inactive`), never carry data we store.
- `api/internal.py` + `core/internal_auth.py` — service-to-service API for the agent (security surface). Mounted **without** the `/api` prefix on purpose: `Caddyfile` proxies only `/api/*` and `/agent/*`, so `/internal/*` exists on the Compose network and nowhere public. Auth is a shared secret (`INTERNAL_API_TOKEN`) compared with `secrets.compare_digest`; an **unset secret disables the route (503) rather than opening it** — the empty-header-matches-empty-config trap. Today it exposes one route, `POST /internal/refresh`, which the chat agent's `refresh_bank_data` tool calls so a user can ask chat to re-sync. The caller names the user it acts for; it may because it verified that user's Clerk token itself.
- `services/refresh.py` — `refresh_user_data`, behind `/internal/refresh`. With no provider wired it reports refreshing as unavailable (`provider_configured: false`), which the agent tool relays honestly. When Plaid refresh fills it in, keep the spend guards here (TTL, claim-before-call, so "refresh my accounts" asked five times bills one round) and keep results asynchronous: provider answers arrive by webhook, so nothing in this path may report fresh data synchronously. The `accounts.*_refresh_requested_at` ask-clocks are kept for that work.
- `core/rls.py` — tenant isolation DDL for the agent's SQL tool, enforced by Postgres, not the model. Creates the dedicated `chat_readonly` LOGIN role (non-superuser, not the table owner, `NOBYPASSRLS` — injected SQL cannot escalate; `SET ROLE postgres` is denied). SELECT only; the `users` table is never granted; RLS policies scope all tables to the user's enrollments (tables without `user_id` are scoped via EXISTS subqueries walking the FK chain to `enrollments`); identity comes from the `app.current_user_id` session variable set per query by the agent. DDL is idempotent/re-runnable; applied by migration `b7c1d9e2f4a8` and re-applied per-test in both `backend/tests/conftest.py` and `agent/tests/conftest.py`. Backend owns this DDL (it owns the DB schema); the agent service is the consumer.
- `maintenance_worker.py` is a separate process (`just backend-worker`; 12:30 UTC daily) for provider calls that cost money; jobs register in `JOBS` and one failing never skips the rest. Dashboard requests only read stored data and expose `updated_at`; they never call the provider.

**Agent** (`agent/`): the finance chat assistant, a separate service deployed as a **LangGraph Server** (`langgraph.json`; `just agent-dev` runs it on port 2024, prod runs the `langchain/langgraph-api` image built by `agent/Dockerfile`). Threads, checkpointing, streaming, and run history are platform features — there is no chat table or chat route in the FastAPI backend, and the frontend talks to this server directly with the LangGraph SDK.
- `agent_graph/graph.py` — `make_graph(config)` per-run factory registered as graph `finance`. Builds a `deepagents` `create_deep_agent` (Claude via `langchain-anthropic`, model from `CHAT_MODEL`, adaptive thinking with `display: "summarized"` — required for clean replay in the tool loop). The SQL tool is closed over the **verified** identity from `config["configurable"]["langgraph_auth_user"]`; the model never chooses whose data it queries. No sandbox backend → no shell/code execution. The model's tool set is trimmed to exactly three (`execute_postgres_sql_query`, `search_web`, `refresh_bank_data`) and locked by `test_graph.py`.
- `agent_graph/title.py` — `ThreadTitleMiddleware` names each thread. On the first model call of an untitled thread it asks `TITLE_MODEL` (a small model, thinking off) for a 3–6 word title *beside* the main call, so the reply does not wait, and writes it to graph state as `title`. State, not thread metadata: the checkpointer saves it, `threads.search` returns it in `values`, the `values` stream carries it mid-run, and no auth handler is involved. The call is tagged `nostream` so its tokens never reach the reply stream. Best-effort: a failure leaves the thread untitled and the next turn retries. Clients (`conversationTitle` in `frontend/src/lib/agent.ts`, `AgentThread.title` on iOS) fall back to the first user message, which also covers threads made before this existed.
- `agent_graph/refresh_tool.py` — `refresh_bank_data`, the only tool that *spends money*. Takes **no arguments**: the user is closed over from the verified auth context (same discipline as the SQL tool), so the model chooses whether to refresh, never whose data, and has no knob to force past the TTL. It POSTs to the backend's `/internal/refresh`; the spend guards live there, not in the prompt. Reports *asks*, not answers — the provider replies by webhook, so the prompt forbids re-querying and presenting stored numbers as refreshed. Unset `INTERNAL_API_TOKEN` makes the tool report itself unavailable rather than erroring.
- `agent_graph/sql_tool.py` — the single data tool `execute_postgres_sql_query`: one read-only SELECT per call (sqlparse-validated), 5s statement timeout, 200-row cap, connects on its own pool as `chat_readonly` (URL derived from `DATABASE_URL` with username/password swapped; `CHAT_DB_PASSWORD`).
- `agent_graph/llm_usage.py` — per-model-call token accounting: `LLMUsageLogger` (async callback) bound at graph level via `with_config({"callbacks": [...]})` writes one `llm_calls` row per call (usage metadata tokens + detail dicts, model, thread, and owner from run metadata). Table DDL owned by backend (migration `e5f8a2c4b7d1`), never granted to `chat_readonly`; inserts are best-effort (never fail a turn).
- `agent_graph/auth.py` — LangGraph custom auth: `@auth.authenticate` verifies the Clerk JWT (signature + `azp`) for every signed-in user; `@auth.on` stamps `owner` metadata and scopes every resource operation server-side. Thread history remains readable/deletable after expiry, while run and cron creation require Pro/trial plus a linked bank.
- `tests/` — imports backend's schema + RLS modules by path (monorepo, test-only) so the agent is tested against the real DDL; includes prompt-schema drift locks against `EXPOSED_TABLES`.
- `langgraph.e2e.json` + `tests/e2e_auth.py` — E2E-only config with a stub authenticator (`Bearer e2e-<user>`) for exercising platform thread mechanics locally without Clerk. Never used in prod.

**Frontend** (`frontend/src/`): React 19 + TypeScript + Tailwind 4 + shadcn/ui.
- `App.tsx` — Routes wrapped in ClerkProvider. All routes require auth via `ProtectedRoute`.
- **The shell.** `components/shell/AppShell.tsx` owns the app's *one* navigation surface and *one* scroll container per page, built on `components/ui/sidebar.tsx`. The rail is ordered mark → modules (Chat, Accounts) → contextual section → Settings → `UserMenu`; that ordering is load-bearing (primary nav must precede page context) and the mobile drawer belongs to the shell, not to pages. A page contributes rail content by rendering `<RailSection>` (`components/shell/rail-slot.tsx`), which portals into a slot the shell owns — a portal, not a context holding JSX, so streaming tokens don't re-render the shell. `components/Page.tsx` supplies `Page`/`PageHeader`/`PageScroll` with named widths (`data` fills the canvas, `prose`/`form` cap the measure). Never re-implement a rail, drawer, or scroll container inside a page.
- **Modules.** Two peer surfaces: Chat (`/chat`, `pages/ChatPage.tsx` + `components/chat/ThreadList.tsx`, active thread in `?thread=`) and Accounts (`/accounts`, `pages/AccountsPage.tsx` + `components/accounts/AccountList.tsx`, open account in `?account=`). `/` is the default landing and redirects to `/chat`, carrying the search string so pre-`/chat` links (`/?thread=<id>`) still reopen their conversation. Settings (`/settings`) is a hub, not a module: it lives inside the same shell (`components/SettingsLayout.tsx` + `components/settings/SettingsNav.tsx` as its rail section), configures the data sources (Connections) and preferences behind those surfaces, and never hosts the data itself.
- `hooks/useApi.ts` — Generic data fetching hook that injects Clerk auth token.
- `lib/api.ts` — `apiFetch()` helper: base URL `http://localhost:8000/api`, adds Bearer token.
- `lib/agent.ts` — LangGraph SDK `Client` factory (fresh Clerk token per request via `onRequest`) for the agent server (`VITE_AGENT_API_URL`, default `localhost:2024` dev / `/agent` prod behind Caddy). `pages/ChatPage.tsx` uses the SDK's `useStream` hook (assistant `finance`, `threadId`/`onThreadId`) and `client.threads.search/delete` for history — no bespoke SSE code.
- `components/ui/` — design-system component library. App code imports directly from modules (`@/components/ui/button`); the barrel `index.ts` is the registry/external surface only. Feature-scoped components live in `components/<feature>/` (e.g. `components/chat/`) — same code conventions, no barrel/registry/stories obligation. Layered tokens in `src/styles/` (primitives → semantic → typography). Conventions, token rules, shell/rail structure, and Storybook usage: **`docs/design-system.md`**. Follow it when adding/editing UI. `pnpm dead-exports:check` (CI-enforced) fails on unused exports — note it excludes the ui barrel, so a component can be "exported" and still dead; check for real consumers before assuming one exists.
- **Design invariants** (all three were violated before, and the violations are what made the app read as a demo): there is **one** accent, the emerald brand wired through `--primary`, spent on action — primary buttons, send, focus, links, the mark (rail selection is a neutral wash, and neutrals carry no brand tint) — while gains/losses colour *numerals* only; the rail must never share `--background` (see the surface ladder in the design-system doc); and `--chart-*` is a **validated** categorical set, assigned in slot order and never cycled. Re-validate before changing a `--series-*` value.
- Path alias: `@/` maps to `src/`.

**iOS** (`ios/`): native app (in progress). `FinancierKit/` is the pure-Swift SPM core: `BackendAPI/` is a typed client + Codable models mirroring `backend/app/schemas/` field-for-field (change them together — the `ios` CI job regenerates fixtures via `backend/scripts/export_client_fixtures.py` and fails on drift; regenerate locally with `just client-fixtures`); `AgentAPI/` implements the LangGraph Server REST/SSE surface directly (no Swift SDK exists) with an incremental `SSEParser`; `Core/TokenProvider` is the Clerk seam (the package never imports the Clerk SDK; `StaticTokenProvider` matches the e2e stub authenticator). Money decodes via `Money` (Decimal, string-or-number) — never `Double`. All HTTP goes through `URLSession.financier` (ephemeral, no disk cache/cookies) — financial data must not hit the shared on-disk URL cache. `Financier/` is the app target: `project.yml` (XcodeGen) is the source of truth, the `.xcodeproj` is generated output (`just ios-project`). Tests use swift-testing and need full Xcode; the library itself builds with Command Line Tools.

**Data flow (target, with Plaid):** users link banks via Plaid Link → backend exchanges the token and persists the Item + accounts → Plaid webhooks signal new data, the backend syncs it → clients read from `/api/banking/*`.

## Code Style

- **Backend:** Ruff with rules E, W, F, I, B, UP, SIM. Line length 100. Target Python 3.11.
- **Frontend:** Biome. Double quotes, 2-space indent, line width 100, semicolons as needed.
- **FastAPI routes** use `CurrentUserId = Depends(get_current_user_id)` as default parameter values (triggers B008 lint warning — this is intentional, standard FastAPI pattern).

## Environment

Requires `.env` at project root with `VITE_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, and `ANTHROPIC_API_KEY` for the AI chat. The same `.env` is read by both `backend/` and `agent/` (langgraph.json points at `../.env`). See `.env.example`.

LangSmith: `LANGSMITH_API_KEY` both licenses the self-hosted LangGraph Server in prod (self-hosted lite) and enables tracing — threads/runs group per conversation automatically in the LangSmith UI.

PostgreSQL runs locally via pgserver (no Docker). Redis exists only in prod (LangGraph server). In prod (Docker Compose), the agent's platform state (threads/checkpoints) lives in a separate `langgraph` database — created once with `docker compose exec db psql -U postgres -c 'CREATE DATABASE langgraph'` — so the `chat_readonly` role in the `app` database can never reach it.
