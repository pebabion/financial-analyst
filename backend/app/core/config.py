from pathlib import Path

from pydantic_settings import BaseSettings

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_DB_URL_FILE = _PROJECT_ROOT / ".db_url"
_REDIS_URL_FILE = _PROJECT_ROOT / ".redis_url"
_ENV_FILE = _PROJECT_ROOT / ".env"


def _default_database_url() -> str:
    if _DB_URL_FILE.exists():
        return _DB_URL_FILE.read_text().strip()
    return "postgresql://postgres:postgres@localhost:5432/app"


def _default_redis_url() -> str:
    if _REDIS_URL_FILE.exists():
        return _REDIS_URL_FILE.read_text().strip()
    return "redis://localhost:6380/0"


class Settings(BaseSettings):
    PROJECT_NAME: str = "Fullstack Template API"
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

    TELLER_APPLICATION_ID: str = ""
    TELLER_ACCESS_TOKEN: str = ""
    TELLER_CERT_PATH: str = ""
    TELLER_KEY_PATH: str = ""
    TELLER_BASE_URL: str = "https://api.teller.io"

    REDIS_URL: str = _default_redis_url()

    # Password for the restricted `chat_readonly` DB login the agent's SQL
    # tool uses (role + RLS created by migration b7c1d9e2f4a8; the agent
    # service is the consumer). Empty is fine under local trust/peer auth;
    # set it wherever Postgres requires a password (e.g. prod Docker Compose).
    CHAT_DB_PASSWORD: str = ""

    model_config = {"env_file": str(_ENV_FILE), "extra": "ignore"}


settings = Settings()
