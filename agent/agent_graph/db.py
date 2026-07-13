"""App-database engine for the agent's own reads/writes (as the app role).

Used for auth-time environment lookups and usage-row inserts — never for the
model's SQL tool, which connects on its own pool as ``chat_readonly``
(see ``sql_tool.py``).
"""

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from agent_graph.config import settings

_APP_ENGINE: Engine | None = None


def app_engine() -> Engine:
    global _APP_ENGINE
    if _APP_ENGINE is None:
        _APP_ENGINE = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
    return _APP_ENGINE
