"""App-database engine for the agent's own reads/writes (as the app role).

Used for usage-row inserts (llm_calls) — never for the model's SQL tool, which
connects on its own pool as ``chat_readonly`` (see ``sql_tool.py``).
"""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from agent_graph.config import settings

_APP_ENGINE: Engine | None = None


def app_engine() -> Engine:
    global _APP_ENGINE
    if _APP_ENGINE is None:
        _APP_ENGINE = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
    return _APP_ENGINE


_ACTIVE_ENROLLMENT = text(
    "SELECT 1 FROM enrollments WHERE user_id = :user_id AND disconnected_at IS NULL LIMIT 1"
)


def has_active_enrollment(user_id: str) -> bool:
    """Whether the user has at least one live bank connection.

    Read as the app role, not ``chat_readonly``: this is an authorization
    input the server asks for, never something the model can influence.
    Lets a DB failure raise — if the app database is unreachable the SQL tool
    cannot answer anything either, so a 500 is more honest than telling a
    paying user to go link a bank they already have.
    """
    with app_engine().connect() as conn:
        return conn.execute(_ACTIVE_ENROLLMENT, {"user_id": user_id}).first() is not None
