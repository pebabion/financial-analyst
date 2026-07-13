import datetime

from sqlalchemy import Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


class LLMCall(Base):
    """One row per LLM call made by the chat agent (token accounting).

    Written by the agent service's graph-level usage callback
    (``agent/agent_graph/llm_usage.py``); the backend owns the DDL. Never
    granted to ``chat_readonly`` — the agent's SQL tool must not see other
    users' usage.
    """

    __tablename__ = "llm_calls"

    # The LangChain run id of the individual LLM call.
    id: Mapped[str] = mapped_column(String, primary_key=True)
    # The enclosing agent run (trace) — groups the calls of one turn.
    trace_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    thread_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    graph_id: Mapped[str | None] = mapped_column(String, nullable=True)
    user_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    environment: Mapped[str | None] = mapped_column(String, nullable=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, server_default="success")
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Provider detail dicts (cache reads/writes, reasoning tokens, …).
    input_token_details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    output_token_details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    ended_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(nullable=False, default=_utcnow)
