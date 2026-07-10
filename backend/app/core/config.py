import os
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
    # Origins allowed to mint Clerk session tokens (checked against the JWT `azp` claim).
    CLERK_AUTHORIZED_PARTIES: list[str] = [
        "http://localhost:5173",
        "https://financier.pebabion.com",
    ]

    TELLER_APPLICATION_ID: str = ""
    TELLER_ACCESS_TOKEN: str = ""
    TELLER_CERT_PATH: str = ""
    TELLER_KEY_PATH: str = ""
    TELLER_BASE_URL: str = "https://api.teller.io"

    REDIS_URL: str = _default_redis_url()

    # AI chat (LangGraph + Claude)
    ANTHROPIC_API_KEY: str = ""
    CHAT_MODEL: str = "claude-opus-4-8"
    # Password for the restricted `chat_readonly` DB login the SQL tool uses.
    # Empty is fine under local trust/peer auth; set it wherever Postgres
    # requires a password (e.g. the prod Docker Compose DB).
    CHAT_DB_PASSWORD: str = ""

    # LangSmith tracing (optional observability). Off unless TRACING is true
    # AND an API key is set. LangChain reads these from os.environ at runtime,
    # so `_configure_langsmith` mirrors them there (see below).
    LANGSMITH_TRACING: bool = False
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "financial-analyst"

    model_config = {"env_file": str(_ENV_FILE), "extra": "ignore"}


def _configure_langsmith(s: "Settings") -> None:
    """Mirror LangSmith settings into os.environ so LangChain picks them up.

    We read config from `.env` via pydantic, but LangChain/deepagents enable
    tracing by reading os.environ directly. Only export when tracing is on and
    a key is present, so a half-configured setup stays fully off.
    """
    if not (s.LANGSMITH_TRACING and s.LANGSMITH_API_KEY):
        return
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_ENDPOINT"] = s.LANGSMITH_ENDPOINT
    os.environ["LANGSMITH_API_KEY"] = s.LANGSMITH_API_KEY
    os.environ["LANGSMITH_PROJECT"] = s.LANGSMITH_PROJECT


settings = Settings()
_configure_langsmith(settings)
