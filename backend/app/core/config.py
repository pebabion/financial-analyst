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

    # Plaid (bank data; replaces Stripe Financial Connections). One client
    # ID, a distinct secret per environment. PLAID_ENV picks the environment
    # for *new* links only; every stored Item remembers the environment it was
    # created in, so flipping PLAID_ENV never sends a Sandbox token to
    # Production or the reverse.
    PLAID_CLIENT_ID: str = ""
    PLAID_ENV: str = "sandbox"
    PLAID_SANDBOX_SECRET: str = ""
    PLAID_PRODUCTION_SECRET: str = ""
    # Fernet key(s) encrypting Item access tokens at rest. Comma-separated to
    # rotate: the first key encrypts, every key decrypts. Generate one with
    # `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
    PLAID_TOKEN_ENCRYPTION_KEYS: str = ""
    # Optional. The redirect URI must be registered in the Plaid Dashboard
    # (OAuth banks); the webhook URL receives Item and transaction events.
    PLAID_REDIRECT_URI: str = ""
    PLAID_WEBHOOK_URL: str = ""

    # Password for the restricted `chat_readonly` DB login the agent's SQL
    # tool uses (role + RLS created by migration b7c1d9e2f4a8; the agent
    # service is the consumer). Empty is fine under local trust/peer auth;
    # set it wherever Postgres requires a password (e.g. prod Docker Compose).
    CHAT_DB_PASSWORD: str = ""

    # Shared secret for the service-to-service internal API (`/internal/*`,
    # not proxied by Caddy — see app/core/internal_auth.py). The agent presents
    # it to trigger a user-initiated bank-data refresh. Empty means the internal
    # API is DISABLED, never open: an unset secret must not match an empty
    # header.
    INTERNAL_API_TOKEN: str = ""

    model_config = {"env_file": str(_ENV_FILE), "extra": "ignore"}


settings = Settings()
