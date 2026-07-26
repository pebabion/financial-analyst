# Default recipe: list all available commands
default:
    @just --list

# ─── Database ──────────────────────────────────────────────────────

# Start local PostgreSQL (via pgserver)
db-start:
    cd backend && . .venv/bin/activate && python scripts/dev_db.py start

# Stop local PostgreSQL
db-stop:
    cd backend && . .venv/bin/activate && python scripts/dev_db.py stop

# Check if PostgreSQL is running
db-status:
    cd backend && . .venv/bin/activate && python scripts/dev_db.py status

# Stop PostgreSQL and delete all data
db-reset: db-stop
    rm -rf pgdata

# ─── Redis ─────────────────────────────────────────────────────────

# Start local Redis
redis-start:
    cd backend && . .venv/bin/activate && python scripts/dev_redis.py start

# Stop local Redis
redis-stop:
    cd backend && . .venv/bin/activate && python scripts/dev_redis.py stop

# Check if Redis is running
redis-status:
    cd backend && . .venv/bin/activate && python scripts/dev_redis.py status

# Stop Redis and delete all data
redis-reset: redis-stop
    rm -rf redisdata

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

# Run frontend tests with coverage (same invocation as CI — `pnpm test -- --coverage` is broken)
frontend-test-cov:
    cd frontend && pnpm test:coverage

# Run frontend linter (biome + dead-exports, matching the CI job)
frontend-lint:
    cd frontend && pnpm biome check . && pnpm dead-exports:check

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

# Start the paid-provider maintenance worker
backend-worker:
    cd backend && . .venv/bin/activate && python -m app.maintenance_worker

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

# ─── Agent (LangGraph Server) ───────────────────────────────────────

# Create agent virtual environment and install dependencies
agent-install:
    cd agent && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"

# Start the LangGraph dev server (finance chat agent) on port 2024
agent-dev:
    cd agent && . .venv/bin/activate && langgraph dev --no-browser --port 2024

# Run agent tests
agent-test:
    cd agent && . .venv/bin/activate && pytest

# Run agent linter
agent-lint:
    cd agent && . .venv/bin/activate && ruff check . && ruff format --check .

# Fix agent lint issues
agent-lint-fix:
    cd agent && . .venv/bin/activate && ruff check --fix . && ruff format .

# ─── Full Stack ─────────────────────────────────────────────────────

# Install all dependencies
install: frontend-install backend-install agent-install

# Start all dev services (db, backend, agent, frontend)
dev:
    just db-start && just backend-migrate && (just frontend-dev & just backend-dev & just backend-worker & just agent-dev & wait)

# Build the iOS core package (Command Line Tools are sufficient)
ios-build:
    cd ios/FinancierKit && swift build

# Regenerate client drift-lock fixtures (iOS + frontend) from backend pydantic schemas
client-fixtures:
    cd backend && .venv/bin/python scripts/export_client_fixtures.py

# Back-compat alias
ios-fixtures: client-fixtures

# Regenerate the Xcode project from project.yml (xcodegen)
ios-project:
    cd ios/Financier && xcodegen

# Run FinancierKit tests (needs full Xcode — CLT lacks swift-testing/XCTest)
ios-test:
    cd ios/FinancierKit && swift test

# Archive + export a signed Release .ipa for TestFlight/App Store.
# Requires a paid Apple Developer team id (App Store Connect › Membership).
# Automatic signing creates the distribution cert + profile on first run.
# Usage: just ios-release ABCDE12345   → ios/Financier/build/export/Financier.ipa
# Then `just ios-upload`, or drag the .ipa into Transporter. See docs/ios-release.md.
ios-release team_id:
    #!/usr/bin/env bash
    set -euo pipefail
    cd ios/Financier
    xcodegen
    rm -rf build/Financier.xcarchive build/export
    mkdir -p build
    sed "s/__TEAM_ID__/{{team_id}}/" ExportOptions.plist > build/ExportOptions.plist
    xcodebuild -project Financier.xcodeproj -scheme Financier \
      -configuration Release -destination 'generic/platform=iOS' \
      -archivePath build/Financier.xcarchive \
      -allowProvisioningUpdates \
      DEVELOPMENT_TEAM={{team_id}} CODE_SIGN_STYLE=Automatic \
      clean archive
    xcodebuild -exportArchive \
      -archivePath build/Financier.xcarchive \
      -exportOptionsPlist build/ExportOptions.plist \
      -exportPath build/export \
      -allowProvisioningUpdates
    echo "✅ IPA ready:"; ls -1 build/export/*.ipa

# Upload the exported .ipa to App Store Connect (TestFlight) via an
# App Store Connect API key. Set FINANCIER_ASC_KEY_ID and FINANCIER_ASC_ISSUER_ID;
# place AuthKey_<KEYID>.p8 in ~/.appstoreconnect/private_keys/. See docs/ios-release.md.
ios-upload:
    xcrun altool --upload-app -f ios/Financier/build/export/Financier.ipa -t ios \
      --apiKey "$FINANCIER_ASC_KEY_ID" --apiIssuer "$FINANCIER_ASC_ISSUER_ID"

# Run all tests
test: frontend-test backend-test agent-test

# Run all linters
lint: frontend-lint backend-lint agent-lint

# Fix all lint issues
lint-fix: frontend-lint-fix backend-lint-fix agent-lint-fix

# Run all checks (lint + typecheck + test)
check: lint frontend-typecheck test
