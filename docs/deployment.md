# Deployment Guide

This app is deployed to a Hetzner VPS running Docker Compose, with automated CI/CD via GitHub Actions.

## Architecture

```
Internet
  │
  ├── https://financier.pebabion.com
  │         │
  │     ┌───▼───┐
  │     │ Caddy  │  ← Auto HTTPS (Let's Encrypt)
  │     └───┬───┘
  │         │
  │    /api/*  → backend:8000 (FastAPI)
  │    /*      → /srv/frontend (static SPA)
  │
  │     ┌──────────┐   ┌───────┐   ┌─────────┐
  │     │ backend  │──▶│  db   │   │  redis   │
  │     │ worker   │──▶│ PG 16 │   │  7-alpine│
  │     └──────────┘   └───────┘   └─────────┘
```

**Services:**
- **Caddy** — Reverse proxy, static file server, auto HTTPS
- **Backend** — FastAPI (uvicorn), runs migrations on startup
- **Worker** — ARQ background worker (same Docker image as backend)
- **DB** — PostgreSQL 16 Alpine
- **Redis** — Redis 7 Alpine (ARQ job queue)

## Server Setup

### 1. Provision the VPS

- Hetzner Cloud, CX22 (2 vCPU, 4GB RAM) or similar
- Ubuntu 22.04+ or Debian 12+
- SSH key authentication

### 2. Install dependencies

```bash
# As root
apt update && apt upgrade -y
apt install -y docker.io docker-compose-plugin git rsync

# Create deploy user
adduser --disabled-password deploy
usermod -aG docker deploy

# Set up SSH for deploy user
mkdir -p /home/deploy/.ssh
cp ~/.ssh/authorized_keys /home/deploy/.ssh/
chown -R deploy:deploy /home/deploy/.ssh
```

### 3. Clone the repo

```bash
su - deploy
git clone git@github.com:pebabion/financial-analyst.git /opt/financial-analyst
cd /opt/financial-analyst
```

The server needs a GitHub deploy key for `git pull`:

```bash
ssh-keygen -t ed25519 -C "server-deploy-key" -f ~/.ssh/deploy_key -N ""
cat ~/.ssh/deploy_key.pub
# Add this as a Deploy Key in GitHub repo Settings → Deploy keys (read-only)
```

### 4. Create the `.env` file

```bash
cat > /opt/financial-analyst/.env << 'EOF'
# Clerk (production instance)
VITE_CLERK_PUBLISHABLE_KEY=pk_live_...
CLERK_SECRET_KEY=sk_live_...
VITE_CLERK_PRO_PLAN_ID=cplan_...

# Finance agent
ANTHROPIC_API_KEY=sk-ant-...
LINKUP_API_KEY=...
LANGSMITH_API_KEY=lsv2_...
# Password for the restricted chat_readonly database role.
CHAT_DB_PASSWORD=<generate-a-strong-password>

# Teller API
TELLER_APPLICATION_ID=app_...
VITE_TELLER_APPLICATION_ID=app_...
VITE_TELLER_LIVE_ENVIRONMENT=production
TELLER_ACCESS_TOKEN=CHANGE_ME
TELLER_CERT_PATH=/certs/certificate.pem
TELLER_KEY_PATH=/certs/private_key.pem

# Database (used by docker-compose to set Postgres password)
POSTGRES_PASSWORD=<generate-a-strong-password>

# CORS
CORS_ORIGINS=https://financier.pebabion.com
EOF
```

Note: `TELLER_CERT_PATH` and `TELLER_KEY_PATH` point to paths **inside the container** (`/certs/`), which are bind-mounted from `./certs/` on the host.

### 5. Add Teller certificates (production only)

```bash
mkdir -p /opt/financial-analyst/certs
# Copy your Teller production mTLS certs here:
#   certs/certificate.pem
#   certs/private_key.pem
```

Sandbox mode does not require certificates.

### 6. Build and start

```bash
cd /opt/financial-analyst

# Build frontend locally or let CI do it (see CD section below)
# For manual first deploy, build on a machine with Node.js:
#   cd frontend && pnpm install && pnpm build

# Start everything
docker compose up -d --build
```

### 7. Verify

```bash
docker compose ps          # All 5 containers should be running
docker compose logs backend # Should show "Uvicorn running on http://0.0.0.0:8000"
docker compose logs worker  # Should show "Starting worker for 2 functions"
docker compose logs caddy   # Should show "certificate obtained successfully"
curl -s https://financier.pebabion.com/api/health  # Should return 200
```

## DNS Configuration

Point your domain to the VPS IP:

| Type | Name | Value |
|------|------|-------|
| A | financier.pebabion.com | 77.42.24.61 |

Caddy automatically provisions and renews Let's Encrypt TLS certificates.

### Clerk custom domain

If using Clerk with a custom domain (e.g., `clerk.financier.pebabion.com`), add the CNAME records from the Clerk Dashboard → Domains section. Clerk will verify DNS and provision its own SSL.

## CI/CD Pipeline

Pushes to `main` trigger the Deploy workflow (`.github/workflows/deploy.yml`):

1. **CI** — Runs lint, typecheck, tests for both frontend and backend
2. **Build** — Builds frontend with production env vars
3. **Deploy** — rsync frontend dist to server, SSH to pull code + rebuild Docker images

### GitHub Actions Secrets

Set these in repo Settings → Secrets and variables → Actions:

| Secret | Description |
|--------|-------------|
| `SSH_PRIVATE_KEY` | Private key for SSH access to the VPS (deploy user) |
| `VITE_CLERK_PUBLISHABLE_KEY` | Clerk production publishable key |
| `VITE_TELLER_APPLICATION_ID` | Teller application ID |
| `VITE_TELLER_LIVE_ENVIRONMENT` | Teller environment used by the app's Live tier (`production`) |
| `VITE_CLERK_PRO_PLAN_ID` | Clerk Pro plan ID (production) |

Server-only secrets such as `ANTHROPIC_API_KEY`, `LINKUP_API_KEY`,
`LANGSMITH_API_KEY`, and `CHAT_DB_PASSWORD` live in
`/opt/financial-analyst/.env` on the VPS. They are loaded directly into the
agent container by Docker Compose and do not need to be duplicated in GitHub
Actions secrets. CI uses mocked external API responses rather than live Linkup
requests.

### How it works

```
push to main
  → CI workflow (lint + test + typecheck + build)
  → Deploy job:
      1. Checkout + build frontend (with VITE_ env vars from secrets)
      2. rsync frontend/dist/ to server
      3. SSH to server:
         - git pull origin main
         - docker compose build backend worker
         - docker compose up -d --remove-orphans
```

The backend Docker image runs `alembic upgrade head` on startup (via `entrypoint.sh`), so database migrations are applied automatically on each deploy.

## Manual Deployment

If you need to deploy without CI:

```bash
# On your local machine
cd frontend
VITE_CLERK_PUBLISHABLE_KEY=pk_live_... \
VITE_TELLER_APPLICATION_ID=app_... \
VITE_TELLER_LIVE_ENVIRONMENT=production \
VITE_CLERK_PRO_PLAN_ID=cplan_... \
pnpm build

rsync -avz --delete frontend/dist/ deploy@77.42.24.61:/opt/financial-analyst/frontend/dist/

# On the server
ssh deploy@77.42.24.61
cd /opt/financial-analyst
git pull origin main
docker compose build backend worker
docker compose up -d --remove-orphans
```

## Common Operations

### View logs

```bash
docker compose logs -f backend    # Follow backend logs
docker compose logs -f worker     # Follow worker logs
docker compose logs -f caddy      # Follow Caddy/HTTPS logs
docker compose logs --tail=50     # Last 50 lines from all services
```

### Restart a service

```bash
docker compose restart backend
docker compose restart worker
```

After adding or rotating an agent environment variable, recreate the agent so
Docker Compose loads the new value:

```bash
docker compose up -d --force-recreate agent
```

### Run a migration manually

```bash
docker compose exec backend alembic upgrade head
```

### Access the database

```bash
docker compose exec db psql -U postgres -d app
```

### Full rebuild

```bash
docker compose down
docker compose up -d --build
```

## Environment Variables Reference

| Variable | Used by | Description |
|----------|---------|-------------|
| `VITE_CLERK_PUBLISHABLE_KEY` | Frontend | Clerk publishable key (baked into JS at build time) |
| `VITE_TELLER_APPLICATION_ID` | Frontend | Teller app ID for Connect widget |
| `VITE_TELLER_LIVE_ENVIRONMENT` | Frontend | Teller environment used by Live (`development` by default; `production` for the paid tier) |
| `VITE_CLERK_PRO_PLAN_ID` | Frontend | Clerk Pro plan ID for billing gate |
| `CLERK_SECRET_KEY` | Backend | Clerk secret key for server-side API |
| `ANTHROPIC_API_KEY` | Agent | Anthropic API key for the finance chat model |
| `LINKUP_API_KEY` | Agent | Linkup API key for public-web search |
| `LANGSMITH_API_KEY` | Agent | LangGraph Server license and LangSmith tracing key |
| `CHAT_DB_PASSWORD` | Backend, Agent | Password for the restricted `chat_readonly` database role |
| `TELLER_APPLICATION_ID` | Backend | Teller app ID |
| `TELLER_ACCESS_TOKEN` | Backend | Legacy single-token (unused with enrollments) |
| `TELLER_CERT_PATH` | Backend | Path to Teller mTLS certificate (inside container) |
| `TELLER_KEY_PATH` | Backend | Path to Teller mTLS private key (inside container) |
| `POSTGRES_PASSWORD` | Docker Compose | PostgreSQL password |
| `DATABASE_URL` | Backend | Auto-set by docker-compose to point to `db` service |
| `REDIS_URL` | Backend | Auto-set by docker-compose to point to `redis` service |
| `CORS_ORIGINS` | Backend | Allowed CORS origins (comma-separated) |
