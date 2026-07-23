"""The agent's single data tool: one read-only SELECT per call, guarded by RLS.

Tenant isolation is enforced by the database, not the model. The tool connects
on a dedicated pool authenticated **as** the unprivileged ``chat_readonly``
login role (never the app's owner/superuser connection), so injected SQL cannot
escalate to a privileged role. Each query runs in a read-only transaction with
the requesting user's identity in session variables; row-level-security
policies (owned and migrated by ``backend/app/core/rls.py``) scope every table
to that user's active enrollments, and ``enrollments.access_token`` is never
granted at all.
"""

import datetime
import json
from decimal import Decimal
from typing import Any

import sqlparse
from langchain_core.tools import BaseTool, tool
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import DBAPIError

from agent_graph.config import settings

# Must match the role created by backend's RLS migration (app.core.rls.CHAT_ROLE).
CHAT_ROLE = "chat_readonly"

_MAX_ROWS = 200
_STATEMENT_TIMEOUT_MS = 5_000
# The row cap and statement timeout bound row count and CPU, but not the size
# of a single cell: `SELECT repeat('x', 20000000)` returns a 20 MB string well
# within the timeout, which would flood the model's context and blow up token
# cost. Cap each stringified cell, and the whole serialized payload, so one
# query can't do that. Legitimate finance answers are aggregates, not blobs.
_MAX_CELL_CHARS = 8_000
_MAX_PAYLOAD_BYTES = 512_000
_TRUNCATION_MARKER = "…[truncated]"


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime.date | datetime.datetime):
        return value.isoformat()
    if isinstance(value, str) and len(value) > _MAX_CELL_CHARS:
        return value[:_MAX_CELL_CHARS] + _TRUNCATION_MARKER
    return value


def _sql_literal(value: str) -> str:
    """A single-quoted SQL string literal with quotes escaped. Used only for
    the SET LOCAL identity values (which cannot take bind params); inputs are
    the verified user id and environment, never model output."""
    return "'" + value.replace("'", "''") + "'"


def _validate_select(query: str) -> str | None:
    """Allow exactly one SELECT (or WITH ... SELECT) statement, nothing else."""
    statements = [s for s in sqlparse.parse(query) if s.token_first(skip_cm=True) is not None]
    if len(statements) != 1:
        return "Provide exactly one SQL statement per call."
    first = statements[0].token_first(skip_cm=True)
    if first.normalized.upper() not in ("SELECT", "WITH"):
        return "Only read-only SELECT statements are allowed."
    return None


# One chat-role engine per database URL, so tests pointed at app_test and the
# service pointed at app each get the right one.
_CHAT_ENGINES: dict[str, Engine] = {}


def chat_engine(database_url: str | None = None) -> Engine:
    """A pooled engine that connects as the restricted ``chat_readonly`` role.

    Derived from the app database URL (same host/database) with the username —
    and password, where configured — swapped for the chat role's.
    """
    chat_url = make_url(database_url or settings.DATABASE_URL).set(username=CHAT_ROLE)
    if settings.CHAT_DB_PASSWORD:
        chat_url = chat_url.set(password=settings.CHAT_DB_PASSWORD)
    key = chat_url.render_as_string(hide_password=False)
    if key not in _CHAT_ENGINES:
        _CHAT_ENGINES[key] = create_engine(chat_url)
    return _CHAT_ENGINES[key]


def build_sql_tool(user_id: str, environment: str, database_url: str | None = None) -> BaseTool:
    """The SQL tool, closed over the authenticated caller's identity.

    ``make_graph`` is invoked per run with the run's config, so the identity
    here always comes from the verified auth context — never from model input.
    """
    engine = chat_engine(database_url)

    @tool
    def execute_postgres_sql_query(query: str) -> str:
        """Run one read-only PostgreSQL SELECT against the user's finance data.

        Row-level security already scopes results to the current user — do not
        filter by user id. Exactly one SELECT statement per call; writes are
        rejected. Returns JSON: {"columns": [...], "rows": [[...], ...]}.

        Args:
            query: A single SELECT (or WITH ... SELECT) statement.
        """
        error = _validate_select(query)
        if error:
            return json.dumps({"error": error})

        with engine.connect() as conn:
            txn = conn.begin()
            try:
                conn.execute(text("SET TRANSACTION READ ONLY"))
                conn.execute(text(f"SET LOCAL statement_timeout = {_STATEMENT_TIMEOUT_MS}"))
                # Set tenant identity with SET LOCAL *commands*, out of band from
                # the model's query — never via set_config(), which the chat
                # role has had revoked (see backend app.core.rls). SET cannot
                # appear inside the single SELECT/WITH the model is allowed, so
                # model-authored SQL has no way to reassign app.current_user_id /
                # app.current_env and read another tenant's rows. SET takes no
                # bind params, so the values are inlined as escaped literals;
                # both come from the verified auth context, not model input.
                conn.execute(text(f"SET LOCAL app.current_user_id = {_sql_literal(user_id)}"))
                conn.execute(text(f"SET LOCAL app.current_env = {_sql_literal(environment)}"))
                result = conn.execute(text(query))
                columns = list(result.keys())
                fetched = result.fetchmany(_MAX_ROWS + 1)
            except DBAPIError as exc:
                # Surface the Postgres error so the model can fix its query
                # (permission denied, syntax error, timeout, read-only violation).
                return json.dumps({"error": str(exc.orig).strip()})
            finally:
                txn.rollback()

        truncated = len(fetched) > _MAX_ROWS
        rows = [[_json_value(v) for v in row] for row in fetched[:_MAX_ROWS]]
        payload = {
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
        }
        serialized = json.dumps(payload)
        if len(serialized.encode()) > _MAX_PAYLOAD_BYTES:
            # Many small-but-numerous cells can still exceed the budget even
            # with per-cell caps; drop rows until it fits rather than hand the
            # model a megabyte of context.
            while rows and len(json.dumps(payload).encode()) > _MAX_PAYLOAD_BYTES:
                rows.pop()
            payload["rows"] = rows
            payload["row_count"] = len(rows)
            payload["truncated"] = True
            serialized = json.dumps(payload)
        return serialized

    return execute_postgres_sql_query
