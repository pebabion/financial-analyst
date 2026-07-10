# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

**Full stack development:**
```bash
just dev          # Start everything (db, redis, migrations, backend, worker, frontend)
just check        # Lint + typecheck + test (all)
```

**Backend (Python/FastAPI):**
```bash
just backend-dev              # Uvicorn on port 8000 with reload
just backend-test             # pytest (80% coverage required)
just backend-lint             # Ruff check
just backend-lint-fix         # Ruff auto-fix
just backend-migrate          # alembic upgrade head
just backend-migration "msg"  # Create new Alembic migration
just backend-worker           # Start ARQ background worker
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

**Database & Redis:**
```bash
just db-start / db-stop / db-status / db-reset
just redis-start / redis-stop / redis-status / redis-reset
```

Run a single backend test: `cd backend && .venv/bin/pytest tests/test_file.py::test_name`
Run a single frontend test: `cd frontend && pnpm vitest run src/path/to/file.test.ts`

## Pre-commit Hooks

Git hooks live in `.githooks/`. Set them up with:
```bash
git config core.hooksPath .githooks
```
The pre-commit hook runs biome (frontend) and ruff (backend) on staged files.

## Architecture

Full-stack financial dashboard that syncs bank data via the Teller API.

**Backend** (`backend/app/`): FastAPI app on port 8000. All routes are under `/api`.
- `core/config.py` — Pydantic Settings, reads `.env` from project root. DB and Redis URLs auto-detected from `.db_url`/`.redis_url` files written by pgserver/redis scripts.
- `core/auth.py` — Extracts Clerk user ID (`sub` claim) from JWT Bearer token. No signature verification yet (TODO).
- `core/teller.py` — Returns httpx client with mTLS certs for Teller API. Takes `access_token` parameter per-enrollment.
- `api/` — Route modules (health, teller, users, connections, worker, chat). Each defines its own `APIRouter`.
- `api/chat.py` — `POST /api/chat` streams SSE events (`conversation`/`text`/`tool_use`/`error`/`done`) from the finance agent. Client sends one new message + optional `conversation_id`; prior turns live server-side in LangGraph Postgres checkpoints keyed by the conversation id (= thread_id). Also `GET/DELETE /api/chat/conversations[/{id}]` for history. Thread ownership is enforced here via the `conversations` table (user + environment → 404) — the checkpointer has no notion of a user. Requires `ANTHROPIC_API_KEY` (503 otherwise).
- `models/teller.py` — SQLAlchemy models: Enrollment, Account, Balance, Transaction. Enrollment stores per-user Teller access tokens; Account has FK to Enrollment.
- `services/teller_sync.py` — Iterates all active enrollments, syncs accounts/balances/transactions via upsert.
- `services/finance_agent.py` — Deep agent built with LangChain's `deepagents` (`create_deep_agent`; Claude via `langchain-anthropic`, model from `CHAT_MODEL`). The harness adds planning (`write_todos`), a virtual state-backed filesystem, and subagents (`task`); no sandbox backend is attached, so there is no shell/code execution. Single data tool: `execute_postgres_sql_query` — one read-only SELECT per call, validated with sqlparse, 5s statement timeout, 200-row cap. When streaming, only `langgraph_node == "model"` events are user-facing. Conversation state is checkpointed via `PostgresSaver` (`langgraph-checkpoint-postgres`) on its own psycopg3 pool connecting as the app role (never `chat_readonly`); `_checkpointer` runs the library's own `setup()` migrations lazily on first use — no Alembic revision needed for checkpoint-table upgrades. Transcripts are read back through the compiled graph's `get_state` (the raw checkpointer returns uninflated blobs).
- `core/rls.py` — tenant isolation for the SQL tool, enforced by Postgres, not the model. The tool **connects on its own pool as the dedicated `chat_readonly` LOGIN role** (`finance_agent._chat_engine`, URL derived from the app engine with the username/password swapped; `CHAT_DB_PASSWORD` for password auth). The role is non-superuser, not the table owner, `NOBYPASSRLS` — so injected SQL cannot escalate (`SET ROLE postgres` is denied). It has SELECT only, `enrollments.access_token` and the `users` table are never granted, and RLS policies scope all tables to the user's active enrollments (tables without `user_id` are scoped via EXISTS subqueries walking the FK chain to `enrollments`); identity comes from `app.current_user_id`/`app.current_env` session vars set per query. DDL is idempotent/re-runnable; applied by migration `b7c1d9e2f4a8` and re-applied per-test in `tests/conftest.py`. The main app and ARQ worker connect as the table owner, so RLS does not affect them.
- `worker.py` — ARQ worker config. Cron runs `sync_teller_job` at 0:00/6:00/12:00/18:00 UTC.

**Frontend** (`frontend/src/`): React 19 + TypeScript + Tailwind 4 + shadcn/ui.
- `App.tsx` — Routes wrapped in ClerkProvider. All routes require auth via `ProtectedRoute`.
- `components/AppLayout.tsx` — Sidebar layout using shadcn `SidebarProvider`.
- `hooks/useApi.ts` — Generic data fetching hook that injects Clerk auth token.
- `hooks/useTellerConnect.ts` — Wraps Teller Connect widget; posts enrollment to backend on success.
- `lib/api.ts` — `apiFetch()` helper: base URL `http://localhost:8000/api`, adds Bearer token.
- `components/ui/` — design-system component library (barrel: `@/components/ui`). Layered tokens in `src/styles/` (primitives → semantic → typography). Conventions, token rules, and Storybook usage: **`docs/design-system.md`**. Follow it when adding/editing UI.
- Path alias: `@/` maps to `src/`.

**Data flow:** Users link banks via Teller Connect → enrollment saved to DB → ARQ worker syncs accounts/balances/transactions on schedule → frontend reads from backend API.

## Code Style

- **Backend:** Ruff with rules E, W, F, I, B, UP, SIM. Line length 100. Target Python 3.11.
- **Frontend:** Biome. Double quotes, 2-space indent, line width 100, semicolons as needed.
- **FastAPI routes** use `CurrentUserId = Depends(get_current_user_id)` as default parameter values (triggers B008 lint warning — this is intentional, standard FastAPI pattern).

## Environment

Requires `.env` at project root with `VITE_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, Teller API credentials (`TELLER_APPLICATION_ID`, `VITE_TELLER_APPLICATION_ID`, `TELLER_ACCESS_TOKEN`, `TELLER_CERT_PATH`, `TELLER_KEY_PATH`), and `ANTHROPIC_API_KEY` for the AI chat. See `.env.example`.

Optional LangSmith tracing for the chat agent: set `LANGSMITH_TRACING=true` + `LANGSMITH_API_KEY` (and optionally `LANGSMITH_PROJECT`, default `financial-analyst`). `config._configure_langsmith` mirrors these into `os.environ` so LangChain/deepagents pick them up; tracing stays fully off unless both the flag and a key are set. It's observability only — not a deploy target.

PostgreSQL runs locally via pgserver (no Docker). Redis on port 6380.
