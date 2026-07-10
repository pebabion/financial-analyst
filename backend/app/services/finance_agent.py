"""Deep agent (LangGraph) that answers questions about the current user's finances.

Built on LangChain's ``deepagents`` harness: ``create_deep_agent`` wraps Claude
in a LangGraph agent loop with built-in planning (``write_todos``), a virtual
state-backed filesystem, and subagent delegation (``task``) — plus a single
finance tool: ``execute_postgres_sql_query``. No sandbox/shell backend is
attached, so the agent has no code-execution or host filesystem access.

Conversations are checkpointed in Postgres (LangGraph ``PostgresSaver``) keyed
by thread_id: each request sends only the new user message and the agent
resumes from its saved state. Thread ownership is enforced by the API layer
via the ``conversations`` table — never by the checkpointer itself.

Tenant isolation is enforced by the database, not the model. The tool connects
on a dedicated pool authenticated **as** the unprivileged ``chat_readonly``
login role (never the app's owner/superuser connection), so injected SQL cannot
escalate to a privileged role. Each query runs in a read-only transaction with
the requesting user's identity in session variables; row-level-security policies
(see ``app.core.rls``) scope every table to that user's active enrollments, and
``enrollments.access_token`` is never granted at all.
"""

import datetime
import json
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import sqlparse
from deepagents import create_deep_agent
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rls import CHAT_ROLE

# One assistant turn may need several tool round-trips, but a runaway loop
# should fail fast rather than burn tokens.
_RECURSION_LIMIT = 25
_MAX_ROWS = 200
_STATEMENT_TIMEOUT_MS = 5_000

_SYSTEM_PROMPT = """\
You are a personal finance assistant inside a dashboard that syncs the user's real \
bank accounts, balances, and transactions. Answer questions by querying the database \
with the execute_postgres_sql_query tool; never invent accounts, balances, or \
transactions. If a query returns no data, say so and suggest the user link a bank \
account.

Today's date is {today}.

Database (PostgreSQL). You can read these tables:
- enrollments(id, user_id, institution_id, institution_name, environment, \
created_at, disconnected_at) — one row per linked bank connection.
- accounts(id, enrollment_id, institution_id, institution_name, name, type, \
subtype, currency, last_four, status, synced_at) — bank accounts, e.g. \
type='depository', subtype='checking'.
- balances(account_id, available, ledger, updated_at) — one row per account.
- transactions(id, account_id, date, description, amount, status, type, category, \
details, synced_at) — status is 'posted' or 'pending'; category is a lowercase \
slug like 'food_and_drink'; details is an opaque JSONB blob, ignore it unless \
explicitly asked.

Joins: accounts.enrollment_id = enrollments.id; balances.account_id = accounts.id; \
transactions.account_id = accounts.id. (columns like amount/available are numeric; \
date is a DATE, the *_at columns are timestamps.)

Row-level security automatically scopes every query to the current user's data — \
do NOT filter by user id, environment, or enrollment status; it is already done \
for you. Write one plain SELECT statement per call (WITH ... SELECT is fine); \
writes and multiple statements are rejected. Results are capped at {max_rows} \
rows, so aggregate in SQL (SUM/GROUP BY/date_trunc) instead of fetching raw rows \
when possible, and use LIMIT for top-N questions.

Notes on the data:
- Transaction amounts are signed: negative means money out (spending, payments), \
positive means money in (income, refunds, deposits).
- Amounts are in each account's currency (usually USD). Format money with the \
currency symbol and two decimals.
- Exclude 'pending' transactions from spending totals unless asked; mention \
pending activity when relevant.

Keep answers concise and grounded in the retrieved numbers. When you list \
transactions or totals, prefer a short readable summary over a raw dump.

Most questions are answerable with one or two queries — skip todo planning, \
files, and subagents for simple lookups. Reserve them for genuinely multi-step \
analyses (e.g. comparing spending across several months and categories).\
"""


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime.date | datetime.datetime):
        return value.isoformat()
    return value


def _validate_select(query: str) -> str | None:
    """Allow exactly one SELECT (or WITH ... SELECT) statement, nothing else."""
    statements = [s for s in sqlparse.parse(query) if s.token_first(skip_cm=True) is not None]
    if len(statements) != 1:
        return "Provide exactly one SQL statement per call."
    first = statements[0].token_first(skip_cm=True)
    if first.normalized.upper() not in ("SELECT", "WITH"):
        return "Only read-only SELECT statements are allowed."
    return None


# One chat-role engine per underlying app engine (keyed by connection URL), so
# tests pointed at app_test and the app pointed at app each get the right one.
_CHAT_ENGINES: dict[str, Engine] = {}


def _chat_engine(app_engine: Engine) -> Engine:
    """A pooled engine that connects as the restricted ``chat_readonly`` role.

    Derived from the app engine's URL (same host/database) with the username —
    and password, where configured — swapped for the chat role's.
    """
    chat_url = app_engine.url.set(username=CHAT_ROLE)
    if settings.CHAT_DB_PASSWORD:
        chat_url = chat_url.set(password=settings.CHAT_DB_PASSWORD)
    key = chat_url.render_as_string(hide_password=False)
    if key not in _CHAT_ENGINES:
        _CHAT_ENGINES[key] = create_engine(chat_url)
    return _CHAT_ENGINES[key]


# One checkpointer per underlying database (keyed by connection URL), same
# pattern as _CHAT_ENGINES. The checkpointer connects as the app's own role
# (the table owner), NOT chat_readonly — checkpoints are server-side state the
# agent's SQL tool must never be able to read.
_CHECKPOINTERS: dict[str, PostgresSaver] = {}


def _checkpointer(app_engine: Engine) -> PostgresSaver:
    """A PostgresSaver on its own psycopg3 pool, set up (idempotently) on first use.

    ``setup()`` manages the LangGraph checkpoint tables with the library's own
    versioned migrations, so upgrades apply automatically without an Alembic
    revision.
    """
    conninfo = app_engine.url.render_as_string(hide_password=False)
    # SQLAlchemy URLs may carry a driver suffix (postgresql+psycopg2://);
    # psycopg3 wants a plain postgresql:// conninfo.
    scheme, _, rest = conninfo.partition("://")
    conninfo = f"{scheme.split('+')[0]}://{rest}"
    if conninfo not in _CHECKPOINTERS:
        pool = ConnectionPool(
            conninfo,
            min_size=0,
            max_size=4,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        )
        saver = PostgresSaver(pool)
        saver.setup()
        _CHECKPOINTERS[conninfo] = saver
    return _CHECKPOINTERS[conninfo]


def build_tools(db: Session, user_id: str, environment: str) -> list[BaseTool]:
    """Build the SQL tool, closed over the caller's identity and environment."""
    engine = _chat_engine(db.get_bind().engine)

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
                conn.execute(
                    text(
                        "SELECT set_config('app.current_user_id', :uid, true), "
                        "set_config('app.current_env', :env, true)"
                    ),
                    {"uid": user_id, "env": environment},
                )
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
        return json.dumps(
            {"columns": columns, "rows": rows, "row_count": len(rows), "truncated": truncated}
        )

    return [execute_postgres_sql_query]


def _build_model() -> BaseChatModel:
    return ChatAnthropic(
        model=settings.CHAT_MODEL,
        api_key=settings.ANTHROPIC_API_KEY,
        max_tokens=4096,
        # "summarized" (not the default "omitted") so thinking blocks carry text
        # and replay cleanly across the agent's tool-calling loop; an empty
        # thinking block is rejected on the follow-up request. Thinking is
        # filtered out of the user-facing answer in _chunk_text.
        thinking={"type": "adaptive", "display": "summarized"},
    )


def build_agent(db: Session, user_id: str, environment: str, model: BaseChatModel | None = None):
    """Create the deep agent: Claude + the SQL tool + the deepagents harness.

    Checkpointed in Postgres: conversation state (messages, todos, virtual
    files) persists per thread_id, so each request only sends the new message.
    """
    return create_deep_agent(
        model=model or _build_model(),
        tools=build_tools(db, user_id, environment),
        system_prompt=_SYSTEM_PROMPT.format(
            today=datetime.date.today().isoformat(), max_rows=_MAX_ROWS
        ),
        checkpointer=_checkpointer(db.get_bind().engine),
    )


def _chunk_text(chunk) -> str:
    """Extract plain text from a message chunk (Anthropic content-block aware)."""
    content = getattr(chunk, "content", None)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return ""


def stream_chat(
    message: str,
    thread_id: str,
    db: Session,
    user_id: str,
    environment: str,
    model: BaseChatModel | None = None,
) -> Iterator[dict]:
    """Run the agent for one user message on a thread, yielding streaming events.

    Prior turns live in the Postgres checkpointer keyed by ``thread_id`` — the
    caller MUST have verified the thread belongs to this user (the checkpointer
    itself has no notion of ownership).

    Events: {"type": "text", "text": ...} for answer tokens and
    {"type": "tool_use", "name": ...} when the agent starts a tool call.
    """
    agent = build_agent(db, user_id, environment, model)

    for chunk, metadata in agent.stream(
        {"messages": [HumanMessage(content=message)]},
        stream_mode="messages",
        config={
            "recursion_limit": _RECURSION_LIMIT,
            "configurable": {"thread_id": thread_id},
        },
    ):
        # Only the top-level "model" node produces the user-facing answer;
        # tool results and subagent-internal messages are skipped.
        if metadata.get("langgraph_node") != "model":
            continue
        # Streaming chunks carry tool_call_chunks; full messages (non-streaming
        # models) carry tool_calls. Announce each tool call once, by name.
        tool_calls = getattr(chunk, "tool_call_chunks", None) or getattr(chunk, "tool_calls", None)
        for tc in tool_calls or []:
            if tc.get("name"):
                yield {"type": "tool_use", "name": tc["name"]}
        text_delta = _chunk_text(chunk)
        if text_delta:
            yield {"type": "text", "text": text_delta}


def thread_messages(thread_id: str, db: Session, user_id: str, environment: str) -> list[dict]:
    """The user-visible transcript of a thread, from the checkpointer.

    Returns [{"role": "user"|"assistant", "content": ...}], skipping tool
    results, tool-call-only turns, and thinking blocks. Empty list if the
    thread has no checkpoint yet. Caller must have verified ownership.

    Goes through the compiled graph's ``get_state`` (not the raw checkpointer)
    because the saver stores channel values as blobs only the graph inflates.
    Building the agent is cheap — no model call happens on a state read.
    """
    agent = build_agent(db, user_id, environment)
    state = agent.get_state({"configurable": {"thread_id": thread_id}})
    messages = state.values.get("messages", [])

    transcript = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            transcript.append({"role": "user", "content": _chunk_text(msg)})
        elif isinstance(msg, AIMessage):
            text_content = _chunk_text(msg)
            if text_content:  # skip tool-call-only turns
                transcript.append({"role": "assistant", "content": text_content})
    return transcript


def delete_thread(thread_id: str, db: Session) -> None:
    """Remove a thread's checkpoints. Caller must have verified ownership."""
    _checkpointer(db.get_bind().engine).delete_thread(thread_id)
