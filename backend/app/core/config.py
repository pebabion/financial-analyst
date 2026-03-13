from pathlib import Path

from pydantic_settings import BaseSettings

_DB_URL_FILE = Path(__file__).resolve().parent.parent.parent.parent / ".db_url"


def _default_database_url() -> str:
    if _DB_URL_FILE.exists():
        return _DB_URL_FILE.read_text().strip()
    return "postgresql://postgres:postgres@localhost:5432/app"


class Settings(BaseSettings):
    PROJECT_NAME: str = "Fullstack Template API"
    DATABASE_URL: str = _default_database_url()
    CLERK_SECRET_KEY: str = ""
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
