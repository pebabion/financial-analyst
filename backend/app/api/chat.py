"""Chat endpoint: streams answers about the user's finances from the LangGraph agent."""

import json
import logging
from collections.abc import Iterator
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.authorization import ActiveEnvironment
from app.core.config import settings
from app.core.database import CurrentDB
from app.services.finance_agent import stream_chat

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=10_000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@router.post("")
def chat(
    req: ChatRequest,
    user_id: str = CurrentUserId,
    environment: str = ActiveEnvironment,
    db: Session = CurrentDB,
):
    """Stream the assistant's answer as server-sent events.

    Events: {"type": "text"|"tool_use"|"error"|"done", ...}. The client sends the
    full conversation history each turn; the server is stateless.
    """
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="AI chat is not configured (ANTHROPIC_API_KEY is missing).",
        )
    if req.messages[-1].role != "user":
        raise HTTPException(status_code=400, detail="Last message must be from the user.")

    messages = [m.model_dump() for m in req.messages]

    def event_stream() -> Iterator[str]:
        try:
            for event in stream_chat(messages, db, user_id, environment):
                yield _sse(event)
        except Exception:
            logger.exception("Chat stream failed")
            yield _sse(
                {"type": "error", "message": "Something went wrong answering that. Try again."}
            )
        yield _sse({"type": "done"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
