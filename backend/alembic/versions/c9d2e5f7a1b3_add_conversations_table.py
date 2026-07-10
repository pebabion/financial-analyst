"""Add conversations table for chat history (LangGraph thread ownership)

Revision ID: c9d2e5f7a1b3
Revises: b7c1d9e2f4a8
Create Date: 2026-07-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c9d2e5f7a1b3"
down_revision: str | None = "b7c1d9e2f4a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Ownership table for chat threads: id doubles as the LangGraph checkpointer
    # thread_id. Deliberately NOT granted to chat_readonly (the agent's SQL role),
    # so injected SQL cannot enumerate other users' conversations. The LangGraph
    # checkpoint tables themselves are created/migrated by PostgresSaver.setup()
    # at first use, and are likewise never granted to chat_readonly.
    op.create_table(
        "conversations",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("environment", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_conversations_user_id"), "conversations", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_conversations_user_id"), table_name="conversations")
    op.drop_table("conversations")
