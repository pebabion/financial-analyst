"""Add Plaid Items and Plaid Link sessions.

``plaid_items`` holds each Item's encrypted access token. Neither table is in
``EXPOSED_TABLES``; re-applying the chat RLS keeps both invisible to the
agent's ``chat_readonly`` role (test_chat_grants locks this).

Revision ID: c5d40dc226ca
Revises: 13f4c84b4ba0
Create Date: 2026-12-04
"""

import sqlalchemy as sa

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "c5d40dc226ca"
down_revision: str | None = "13f4c84b4ba0"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "plaid_items",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("enrollment_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("environment", sa.String(), nullable=False),
        sa.Column("access_token_ciphertext", sa.Text(), nullable=False),
        sa.Column("institution_id", sa.String(), nullable=True),
        sa.Column("transactions_cursor", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("removed_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "environment IN ('sandbox', 'production')",
            name="ck_plaid_items_environment",
        ),
        sa.ForeignKeyConstraint(["enrollment_id"], ["enrollments.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("enrollment_id"),
    )
    op.create_index("ix_plaid_items_user_id", "plaid_items", ["user_id"])
    op.create_table(
        "plaid_link_sessions",
        sa.Column("link_token_sha256", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("enrollment_id", sa.String(), nullable=True),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("environment", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("mode IN ('initial', 'update')", name="ck_plaid_link_sessions_mode"),
        sa.CheckConstraint(
            "environment IN ('sandbox', 'production')",
            name="ck_plaid_link_sessions_environment",
        ),
        sa.ForeignKeyConstraint(["enrollment_id"], ["enrollments.id"]),
        sa.PrimaryKeyConstraint("link_token_sha256"),
    )
    op.create_index("ix_plaid_link_sessions_user_id", "plaid_link_sessions", ["user_id"])
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    op.drop_index("ix_plaid_link_sessions_user_id", table_name="plaid_link_sessions")
    op.drop_table("plaid_link_sessions")
    op.drop_index("ix_plaid_items_user_id", table_name="plaid_items")
    op.drop_table("plaid_items")
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)
