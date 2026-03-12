# Default recipe: list all available commands
default:
    @just --list

# ─── Database ──────────────────────────────────────────────────────

db_dir := justfile_directory() / "pgdata"
db_port := "54321"

# Initialize local PostgreSQL data directory
db-init:
    initdb {{db_dir}}

# Start local PostgreSQL
db-start:
    pg_ctl -D {{db_dir}} -l {{db_dir}}/postgres.log -o "-p {{db_port}}" start

# Stop local PostgreSQL
db-stop:
    pg_ctl -D {{db_dir}} stop

# Create the app database
db-create:
    createdb -p {{db_port}} app

# Full database setup (init + start + create + migrate)
db-setup: db-init db-start db-create backend-migrate

# ─── Frontend ───────────────────────────────────────────────────────

# Install frontend dependencies
frontend-install:
    cd frontend && pnpm install

# Start frontend dev server
frontend-dev:
    cd frontend && pnpm dev

# Build frontend for production
frontend-build:
    cd frontend && pnpm build

# Run frontend unit tests
frontend-test:
    cd frontend && pnpm test

# Run frontend tests with coverage
frontend-test-cov:
    cd frontend && pnpm test -- --coverage

# Run frontend linter
frontend-lint:
    cd frontend && pnpm biome check .

# Fix frontend lint issues
frontend-lint-fix:
    cd frontend && pnpm biome check --write .

# Run frontend type checking
frontend-typecheck:
    cd frontend && pnpm tsc --noEmit

# Run Playwright e2e tests
frontend-e2e:
    cd frontend && pnpm exec playwright test

# Install Playwright browsers
frontend-e2e-install:
    cd frontend && pnpm exec playwright install

# ─── Backend ────────────────────────────────────────────────────────

# Create backend virtual environment and install dependencies
backend-install:
    cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"

# Start backend dev server
backend-dev:
    cd backend && . .venv/bin/activate && uvicorn app.main:app --reload --port 8000

# Run backend tests
backend-test:
    cd backend && . .venv/bin/activate && pytest

# Run backend linter
backend-lint:
    cd backend && . .venv/bin/activate && ruff check . && ruff format --check .

# Fix backend lint issues
backend-lint-fix:
    cd backend && . .venv/bin/activate && ruff check --fix . && ruff format .

# Run Alembic migration
backend-migrate:
    cd backend && . .venv/bin/activate && alembic upgrade head

# Create a new Alembic migration
backend-migration message:
    cd backend && . .venv/bin/activate && alembic revision --autogenerate -m "{{message}}"

# ─── Full Stack ─────────────────────────────────────────────────────

# Install all dependencies
install: frontend-install backend-install

# Start both frontend and backend dev servers
dev:
    just frontend-dev & just backend-dev & wait

# Run all tests
test: frontend-test backend-test

# Run all linters
lint: frontend-lint backend-lint

# Fix all lint issues
lint-fix: frontend-lint-fix backend-lint-fix

# Run all checks (lint + typecheck + test)
check: lint frontend-typecheck test
