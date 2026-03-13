# Fullstack Template

A production-ready fullstack application template.

| Layer    | Tech                                          |
|----------|-----------------------------------------------|
| Frontend | Vite, React, TypeScript, Tailwind, shadcn/ui  |
| Backend  | Python, FastAPI, SQLAlchemy, Alembic           |
| Database | PostgreSQL                                     |
| Auth     | Clerk                                          |
| Lint     | Biome (frontend), Ruff (backend)               |
| Test     | Vitest + Playwright (frontend), pytest (backend)|
| CI/CD    | GitHub Actions                                 |

## Prerequisites

- Node.js 22+
- pnpm 10+
- Python 3.11+
- No Docker required (database runs via [pgserver](https://github.com/orm011/pgserver))
- [Just](https://github.com/casey/just) command runner

## Getting Started

```bash
# Clone and install
git clone <repo-url> && cd fullstack-template
cp .env.example .env    # Fill in your keys
just install             # Install all dependencies

# Start database, run migrations, then dev servers
just db-start
just backend-migrate
just dev
```

### Clerk Setup

1. Create a free account at [clerk.com](https://clerk.com)
2. Create an application
3. Copy your keys into `.env`:
   - `VITE_CLERK_PUBLISHABLE_KEY` — from Clerk dashboard
   - `CLERK_SECRET_KEY` — from Clerk dashboard

### Database

PostgreSQL runs locally via [pgserver](https://github.com/orm011/pgserver) — a pip-installable package that bundles Postgres binaries. No Docker or system Postgres install needed. Data persists in the `pgdata/` directory.

```bash
just db-start    # Start PostgreSQL and create DB
just db-stop     # Stop PostgreSQL (data persists)
just db-reset    # Stop and wipe all data
```

## Commands

Run `just` to see all available commands. Key ones:

| Command              | Description                        |
|----------------------|------------------------------------|
| `just dev`           | Start frontend + backend           |
| `just test`          | Run all tests                      |
| `just lint`          | Run all linters                    |
| `just check`         | Lint + typecheck + test            |
| `just db-start`      | Start local PostgreSQL             |
| `just db-stop`       | Stop local PostgreSQL              |
| `just db-reset`      | Stop and wipe all database data    |
| `just backend-migrate` | Run database migrations          |
| `just backend-migration "msg"` | Create new migration    |

## API Documentation

With the backend running, visit:
- Swagger UI: http://localhost:8000/api/docs
- ReDoc: http://localhost:8000/api/redoc
- OpenAPI JSON: http://localhost:8000/api/openapi.json

## Project Structure

```
├── frontend/           # Vite + React + TypeScript
│   ├── src/
│   │   ├── components/ # React components
│   │   ├── pages/      # Page components
│   │   ├── hooks/      # Custom hooks
│   │   └── lib/        # Utilities
│   ├── e2e/            # Playwright tests
│   └── biome.json      # Linter config
├── backend/            # FastAPI + Python
│   ├── app/
│   │   ├── api/        # Route handlers
│   │   ├── core/       # Config, auth, database
│   │   ├── models/     # SQLAlchemy models
│   │   └── schemas/    # Pydantic schemas
│   ├── tests/          # pytest tests
│   └── alembic/        # Database migrations
├── .github/workflows/  # CI/CD
└── justfile            # Task runner
```
