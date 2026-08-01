from pathlib import Path

from pydantic_settings import BaseSettings

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_DB_URL_FILE = _PROJECT_ROOT / ".db_url"
_ENV_FILE = _PROJECT_ROOT / ".env"


def _default_database_url() -> str:
    if _DB_URL_FILE.exists():
        return _DB_URL_FILE.read_text().strip()
    return "postgresql://postgres:postgres@localhost:5432/app"


class Settings(BaseSettings):
    PROJECT_NAME: str = "Financier API"
    DATABASE_URL: str = _default_database_url()
    CLERK_SECRET_KEY: str = ""
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    # Browser origins allowed to mint Clerk session tokens (checked against the
    # JWT `azp` claim when present; native-app tokens carry no `azp` — see
    # app.core.auth.azp_permitted).
    CLERK_AUTHORIZED_PARTIES: list[str] = [
        "http://localhost:5173",
        "https://financier.pebabion.com",
    ]

    # Stripe Financial Connections (bank data; replaces Teller, which is
    # shutting down). Test keys in dev .env, live keys in prod .env.
    STRIPE_SECRET_KEY: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    # Password for the restricted `chat_readonly` DB login the agent's SQL
    # tool uses (role + RLS created by migration b7c1d9e2f4a8; the agent
    # service is the consumer). Empty is fine under local trust/peer auth;
    # set it wherever Postgres requires a password (e.g. prod Docker Compose).
    CHAT_DB_PASSWORD: str = ""

    # Error reporting. Empty DSN disables it entirely (dev, CI, and any
    # deployment that hasn't opted in). See app/core/sentry.py for the
    # privacy settings that apply when it is on.
    SENTRY_DSN: str = ""
    SENTRY_ENVIRONMENT: str = "development"

    # "text" for readable local development, "json" for anything that ships
    # logs to an aggregator (Compose sets json). See app/core/logging.py.
    LOG_FORMAT: str = "text"

    # Shared secret for the service-to-service internal API (`/internal/*`,
    # not proxied by Caddy — see app/core/internal_auth.py). The agent presents
    # it to trigger a user-initiated Stripe refresh. Empty means the internal
    # API is DISABLED, never open: an unset secret must not match an empty
    # header.
    INTERNAL_API_TOKEN: str = ""

    model_config = {"env_file": str(_ENV_FILE), "extra": "ignore"}


settings = Settings()
