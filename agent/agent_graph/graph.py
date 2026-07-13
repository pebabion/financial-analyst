"""Finance deep agent, served by the LangGraph platform.

``make_graph`` is a per-run factory: the platform calls it with the run's
config, which carries the verified auth context (``langgraph_auth_user``, set
by ``agent_graph.auth``). The SQL tool is built closed over that identity, so
the model never chooses whose data it queries.

Threads, checkpointing, and ownership are platform concerns — the server
persists conversation state per thread and the auth handlers scope every
thread operation to its owner. No sandbox/shell backend is attached, so the
agent has no code-execution or host filesystem access.
"""

import datetime

from deepagents import create_deep_agent
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import RunnableConfig

from agent_graph.config import settings
from agent_graph.llm_usage import LLMUsageLogger
from agent_graph.sql_tool import _MAX_ROWS, build_sql_tool

SYSTEM_PROMPT = """\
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


def auth_identity(config: RunnableConfig) -> tuple[str, str]:
    """The verified (user_id, environment) from the run's auth context.

    ``langgraph_auth_user`` is whatever ``@auth.authenticate`` returned — set
    by the platform, unforgeable by the client.
    """
    user = config.get("configurable", {}).get("langgraph_auth_user")
    identity = getattr(user, "identity", None) or (user or {}).get("identity")
    environment = getattr(user, "environment", None) or (user or {}).get("environment")
    if not identity or not environment:
        raise ValueError("Run config is missing the authenticated user context")
    return identity, environment


def build_model() -> BaseChatModel:
    return ChatAnthropic(
        model=settings.CHAT_MODEL,
        api_key=settings.ANTHROPIC_API_KEY,
        max_tokens=4096,
        # "summarized" (not the default "omitted") so thinking blocks carry text
        # and replay cleanly across the agent's tool-calling loop; an empty
        # thinking block is rejected on the follow-up request.
        thinking={"type": "adaptive", "display": "summarized"},
    )


def make_graph(config: RunnableConfig):
    """Per-run graph factory (see langgraph.json). No checkpointer is attached
    here — the platform injects its own Postgres-backed one per thread."""
    user_id, environment = auth_identity(config)
    graph = create_deep_agent(
        model=build_model(),
        tools=[build_sql_tool(user_id, environment)],
        system_prompt=SYSTEM_PROMPT.format(
            today=datetime.date.today().isoformat(), max_rows=_MAX_ROWS
        ),
    )
    # Graph-level callback: propagates to every child runnable, so each model
    # call (subagents included) is metered exactly once into llm_calls.
    return graph.with_config({"callbacks": [LLMUsageLogger()]})
