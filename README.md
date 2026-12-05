# Financier

Link a bank once, and ask your accounts anything. Financier keeps read-only bank
data in sync and puts a Claude agent in front of it that answers from your own
transactions by writing SQL against them.

Four surfaces share one Postgres database and one Clerk identity:

| Surface  | What it is                                                  | Port |
|----------|-------------------------------------------------------------|------|
| Backend  | FastAPI — bank sync, accounts, connections, billing         | 8000 |
| Agent    | LangGraph Server — the chat assistant and its read-only SQL | 2024 |
| Frontend | Vite + React 19 + TypeScript + Tailwind 4 + shadcn/ui       | 5173 |
| iOS      | Native SwiftUI app on `ios/FinancierKit`, a pure-Swift core | —    |

Bank data is read-only. The provider is moving from Stripe Financial Connections
(removed) to Plaid (in progress; see `docs/plaid-migration.md`). The agent reaches it as a dedicated `chat_readonly` Postgres role
under row-level security, so tenant isolation is enforced by the database rather
than by the model — see `backend/app/core/rls.py`.

## Prerequisites

- Node.js 22+ and pnpm 10+
- Python 3.11+
- [Just](https://github.com/casey/just)
- Xcode 26+ for the iOS app (the Swift core builds with Command Line Tools alone)

No Docker for local work: Postgres runs via
[pgserver](https://github.com/orm011/pgserver) and keeps its data in `pgdata/`.
Redis is a production-only dependency of the LangGraph server.

## Getting started

```bash
git clone git@github.com:pebabion/financial-analyst.git && cd financial-analyst
cp .env.example .env    # fill in your keys
just install            # frontend, backend, and agent dependencies
just dev                # database, migrations, then the dev servers
```

`just dev` runs the frontend, backend, maintenance worker, and agent together.
Run `just` on its own to list every recipe.

You need keys for Clerk (auth) and Anthropic (the agent);
`LINKUP_API_KEY` enables the agent's web search. `.env.example` lists all of them,
and both `backend/` and `agent/` read that one file.

## Commands

| Command                        | Description                               |
|--------------------------------|-------------------------------------------|
| `just dev`                     | Everything: db, migrations, all servers    |
| `just check`                   | Lint, typecheck, and test everything       |
| `just test`                    | Frontend, backend, and agent tests         |
| `just db-start` / `-stop` / `-reset` | Local Postgres                       |
| `just backend-migrate`         | `alembic upgrade head`                     |
| `just backend-migration "msg"` | New migration                              |
| `just client-fixtures`         | Regenerate the iOS + frontend drift locks  |
| `just ios-project`             | Regenerate the Xcode project (xcodegen)    |
| `just ios-release <team-id>`   | Signed .ipa for TestFlight                 |

Lint is Biome for the frontend and Ruff for the backend and agent. Tests are
Vitest and Playwright, pytest in both Python services, and swift-testing on iOS.
Install the pre-commit hook with `git config core.hooksPath .githooks`.

## Layout

```
├── backend/      FastAPI: routes, models, RLS DDL, migrations
├── agent/        LangGraph Server: the graph, the SQL tool, custom auth
├── frontend/     React app; design system in src/components/ui + src/styles
├── ios/          FinancierKit (Swift core) + Financier (app target)
├── docs/         Deployment, design system, iOS release, registry
├── Caddyfile     Production reverse proxy
└── docker-compose.yml
```

Wire schemas are drift-locked across all three clients: change a Pydantic schema
and regenerate with `just client-fixtures`, or CI fails.

## API documentation

With the backend running:

- Swagger UI — http://localhost:8000/api/docs
- ReDoc — http://localhost:8000/api/redoc
- OpenAPI JSON — http://localhost:8000/api/openapi.json

## Further reading

- `CLAUDE.md` — architecture in depth, and the merge guardrails
- `docs/deployment.md` — production topology
- `docs/design-system.md` — frontend tokens and component conventions
- `docs/ios-release.md` — archiving and TestFlight
