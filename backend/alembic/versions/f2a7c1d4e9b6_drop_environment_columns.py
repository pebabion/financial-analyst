"""Drop the environment (Demo/Live) columns

Removes the shelved Demo/Live "environment" concept from the schema. The chat
RLS policies are re-applied first (now env-free, per app.core.rls) because the
old ``chat_user_isolation`` policy references ``enrollments.environment`` and
Postgres refuses to drop a column a policy depends on. Then the ``environment``
column is dropped from ``users``, ``enrollments``, and ``llm_calls``.

Revision ID: f2a7c1d4e9b6
Revises: c4d9f1a6b8e3
Create Date: 2026-07-24
"""

import sqlalchemy as sa

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "f2a7c1d4e9b6"
down_revision: str | None = "c4d9f1a6b8e3"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Recreate the (now env-free) RLS policies first so nothing depends on
    # enrollments.environment; apply_chat_rls drops+recreates them idempotently.
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)
    op.drop_column("enrollments", "environment")
    op.drop_column("users", "environment")
    op.drop_column("llm_calls", "environment")


def downgrade() -> None:
    # Restore the columns only. The env-scoped RLS predicate no longer exists in
    # code, so policies stay env-free — a full restore would need the old DDL.
    op.add_column("llm_calls", sa.Column("environment", sa.String(), nullable=True))
    op.add_column(
        "users",
        sa.Column("environment", sa.String(), nullable=False, server_default="sandbox"),
    )
    op.add_column(
        "enrollments",
        sa.Column("environment", sa.String(), nullable=False, server_default="sandbox"),
    )
