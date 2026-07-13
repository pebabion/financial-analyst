"""Per-LLM-call token accounting: one ``llm_calls`` row per model call.

Bound at graph level via ``graph.with_config({"callbacks": [LLMUsageLogger()]})``
(see ``graph.py``); LangChain propagates the callback to every child runnable,
so each model call fires ``on_llm_end`` (or ``on_llm_error``) exactly once —
including calls made by deepagents subagents.

Attribution context (thread, owner, environment, graph) comes from the run
metadata the platform passes to ``on_chat_model_start`` — the auth handler
stamps ``owner``/``environment`` onto every run's metadata, and the platform
adds ``thread_id``/``graph_id``. The table is owned/migrated by backend/
(``llm_calls``) and is never granted to ``chat_readonly``.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
from typing import Any
from uuid import UUID

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.outputs import LLMResult
from sqlalchemy import text

from agent_graph.db import app_engine

logger = logging.getLogger(__name__)

_INSERT = text(
    """
    INSERT INTO llm_calls (
        id, trace_id, thread_id, graph_id, user_id, environment, model, status,
        prompt_tokens, completion_tokens, total_tokens,
        input_token_details, output_token_details,
        started_at, ended_at, created_at
    ) VALUES (
        :id, :trace_id, :thread_id, :graph_id, :user_id, :environment, :model, :status,
        :prompt_tokens, :completion_tokens, :total_tokens,
        :input_token_details, :output_token_details,
        :started_at, :ended_at, :created_at
    )
    ON CONFLICT (id) DO NOTHING
    """
)


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _insert_row(row: dict[str, Any]) -> None:
    with app_engine().begin() as conn:
        conn.execute(_INSERT, row)


class LLMUsageLogger(AsyncCallbackHandler):
    """Writes one ``llm_calls`` row per completed (or failed) model call."""

    def __init__(self) -> None:
        # run_id -> (metadata, started_at); populated at call start so the
        # end/error hooks can attribute the row without a LangSmith run tree.
        self._starts: dict[UUID, tuple[dict[str, Any], datetime.datetime]] = {}

    async def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: Any,
        *,
        run_id: UUID,
        metadata: dict[str, Any] | None = None,
        **_: Any,
    ) -> None:
        self._starts[run_id] = (metadata or {}, _utcnow())

    async def on_llm_end(self, response: LLMResult, *, run_id: UUID, **_: Any) -> None:
        generation = response.generations[0][0] if response.generations else None
        message = getattr(generation, "message", None) if generation else None
        usage = getattr(message, "usage_metadata", None) if message else None
        response_meta = getattr(message, "response_metadata", None) if message else None
        await self._log(run_id, "success", usage or {}, response_meta or {})

    async def on_llm_error(self, error: BaseException, *, run_id: UUID, **_: Any) -> None:
        await self._log(run_id, "error", {}, {})

    async def _log(
        self,
        run_id: UUID,
        status: str,
        usage: dict[str, Any],
        response_meta: dict[str, Any],
    ) -> None:
        meta, started_at = self._starts.pop(run_id, ({}, None))
        row = {
            "id": str(run_id),
            "trace_id": _str_or_none(meta.get("run_id") or meta.get("langgraph_request_id")),
            "thread_id": _str_or_none(meta.get("thread_id")),
            "graph_id": _str_or_none(meta.get("graph_id") or meta.get("assistant_id")),
            "user_id": _str_or_none(meta.get("owner")),
            "environment": _str_or_none(meta.get("environment")),
            "model": _str_or_none(response_meta.get("model_name") or response_meta.get("model")),
            "status": status,
            "prompt_tokens": usage.get("input_tokens"),
            "completion_tokens": usage.get("output_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "input_token_details": _json_or_none(usage.get("input_token_details")),
            "output_token_details": _json_or_none(usage.get("output_token_details")),
            "started_at": started_at,
            "ended_at": _utcnow(),
            "created_at": _utcnow(),
        }
        try:
            await asyncio.to_thread(_insert_row, row)
        except Exception:
            # Usage accounting must never take down a chat turn.
            logger.exception("Failed to record llm_calls row (run_id=%s)", run_id)


def _str_or_none(value: Any) -> str | None:
    return str(value) if value not in (None, "") else None


def _json_or_none(value: Any) -> str | None:
    return json.dumps(value) if value else None
