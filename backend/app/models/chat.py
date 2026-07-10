import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


class Conversation(Base):
    """One chat thread. ``id`` doubles as the LangGraph checkpointer thread_id.

    Ownership (``user_id`` + ``environment``) is enforced here in the API layer:
    the LangGraph checkpoint tables have no notion of a user, so every request
    must resolve the conversation through this table first. ``chat_readonly``
    (the agent's SQL role) has no grant on this table or the checkpoint tables.
    """

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    environment: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(nullable=False, default=_utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        nullable=False, default=_utcnow, onupdate=_utcnow
    )
