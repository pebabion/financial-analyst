"""Add llm_calls table (per-model-call token accounting for the chat agent)

Revision ID: e5f8a2c4b7d1
Revises: b7c1d9e2f4a8
Create Date: 2026-07-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5f8a2c4b7d1"
down_revision: str | None = "b7c1d9e2f4a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Written by the agent service's graph-level usage callback; deliberately
    # NOT granted to chat_readonly (the agent's SQL role) — usage rows span
    # all users.
    op.create_table(
        "llm_calls",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("trace_id", sa.String(), nullable=True),
        sa.Column("thread_id", sa.String(), nullable=True),
        sa.Column("graph_id", sa.String(), nullable=True),
        sa.Column("user_id", sa.String(), nullable=True),
        sa.Column("environment", sa.String(), nullable=True),
        sa.Column("model", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default="success", nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("input_token_details", JSONB(), nullable=True),
        sa.Column("output_token_details", JSONB(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_llm_calls_trace_id"), "llm_calls", ["trace_id"])
    op.create_index(op.f("ix_llm_calls_thread_id"), "llm_calls", ["thread_id"])
    op.create_index(op.f("ix_llm_calls_user_id"), "llm_calls", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_llm_calls_user_id"), table_name="llm_calls")
    op.drop_index(op.f("ix_llm_calls_thread_id"), table_name="llm_calls")
    op.drop_index(op.f("ix_llm_calls_trace_id"), table_name="llm_calls")
    op.drop_table("llm_calls")
