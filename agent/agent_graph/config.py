from pathlib import Path

from pydantic_settings import BaseSettings

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DB_URL_FILE = _PROJECT_ROOT / ".db_url"
_ENV_FILE = _PROJECT_ROOT / ".env"


def _default_database_url() -> str:
    if _DB_URL_FILE.exists():
        return _DB_URL_FILE.read_text().strip()
    return "postgresql://postgres:postgres@localhost:5432/app"


class Settings(BaseSettings):
    """Agent-service settings, read from the project-root .env (same file the
    backend uses). The LangGraph runtime injects its own vars (DATABASE_URI,
    REDIS_URI, LANGSMITH_API_KEY) separately; these are the app-level ones."""

    # The application database (owned/migrated by backend/). The agent reads
    # `users` for environment resolution and finance data via chat_readonly.
    DATABASE_URL: str = _default_database_url()

    CLERK_SECRET_KEY: str = ""
    CLERK_AUTHORIZED_PARTIES: list[str] = [
        "http://localhost:5173",
        "https://financier.pebabion.com",
    ]

    ANTHROPIC_API_KEY: str = ""
    CHAT_MODEL: str = "claude-opus-4-8"
    # Linkup Search API key used by the agent's public-web search tool.
    LINKUP_API_KEY: str = ""
    # Password for the restricted `chat_readonly` DB login the SQL tool uses.
    # Role + RLS policies are owned and migrated by backend/ (app.core.rls).
    CHAT_DB_PASSWORD: str = ""

    model_config = {"env_file": str(_ENV_FILE), "extra": "ignore"}


settings = Settings()
