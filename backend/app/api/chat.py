"""Chat endpoints: conversation history plus SSE streaming from the LangGraph agent."""

import datetime
import json
import logging
import uuid
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.authorization import ActiveEnvironment
from app.core.config import settings
from app.core.database import CurrentDB
from app.models.chat import Conversation
from app.services.finance_agent import delete_thread, stream_chat, thread_messages

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

_TITLE_MAX_LEN = 60


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10_000)
    # Omit to start a new conversation; the stream's first event returns its id.
    conversation_id: str | None = None


class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_at: datetime.datetime


class ConversationDetail(ConversationSummary):
    messages: list[dict]


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def _get_owned_conversation(
    conversation_id: str, user_id: str, environment: str, db: Session
) -> Conversation:
    """The conversation, or 404. This is the ownership boundary for LangGraph
    threads — the checkpointer itself has no notion of a user."""
    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.environment == environment,
        )
        .first()
    )
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


def _title_from(message: str) -> str:
    title = " ".join(message.split())
    return title[: _TITLE_MAX_LEN - 1] + "…" if len(title) > _TITLE_MAX_LEN else title


@router.post("")
def chat(
    req: ChatRequest,
    user_id: str = CurrentUserId,
    environment: str = ActiveEnvironment,
    db: Session = CurrentDB,
):
    """Stream the assistant's answer as server-sent events.

    Events: {"type": "conversation"|"text"|"tool_use"|"error"|"done", ...}.
    The client sends one new message per turn; prior turns live in the
    LangGraph Postgres checkpointer keyed by the conversation id.
    """
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="AI chat is not configured (ANTHROPIC_API_KEY is missing).",
        )

    if req.conversation_id is not None:
        conversation = _get_owned_conversation(req.conversation_id, user_id, environment, db)
    else:
        conversation = Conversation(
            id=str(uuid.uuid4()),
            user_id=user_id,
            environment=environment,
            title=_title_from(req.message),
        )
        db.add(conversation)
        db.commit()

    conversation_id = conversation.id

    def event_stream() -> Iterator[str]:
        yield _sse({"type": "conversation", "id": conversation_id})
        try:
            for event in stream_chat(req.message, conversation_id, db, user_id, environment):
                yield _sse(event)
            # Bump updated_at so the conversation sorts to the top of the list.
            db.query(Conversation).filter(Conversation.id == conversation_id).update(
                {"updated_at": datetime.datetime.now(datetime.UTC)}
            )
            db.commit()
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


@router.get("/conversations")
def list_conversations(
    user_id: str = CurrentUserId,
    environment: str = ActiveEnvironment,
    db: Session = CurrentDB,
) -> list[ConversationSummary]:
    """The current user's conversations in the active environment, newest first."""
    rows = (
        db.query(Conversation)
        .filter(Conversation.user_id == user_id, Conversation.environment == environment)
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )
    return [ConversationSummary(id=c.id, title=c.title, updated_at=c.updated_at) for c in rows]


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    user_id: str = CurrentUserId,
    environment: str = ActiveEnvironment,
    db: Session = CurrentDB,
) -> ConversationDetail:
    """A conversation's user-visible transcript, reconstructed from the checkpoint."""
    conversation = _get_owned_conversation(conversation_id, user_id, environment, db)
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        updated_at=conversation.updated_at,
        messages=thread_messages(conversation.id, db, user_id, environment),
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    user_id: str = CurrentUserId,
    environment: str = ActiveEnvironment,
    db: Session = CurrentDB,
) -> None:
    """Delete a conversation and its LangGraph checkpoints."""
    conversation = _get_owned_conversation(conversation_id, user_id, environment, db)
    delete_thread(conversation.id, db)
    db.delete(conversation)
    db.commit()
