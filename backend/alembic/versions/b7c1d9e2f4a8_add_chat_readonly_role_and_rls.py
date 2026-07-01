"""Add chat_readonly role and row-level security for the chat SQL tool

Revision ID: b7c1d9e2f4a8
Revises: 01ef9a07c27d
Create Date: 2026-07-01
"""

from alembic import op

from app.core.config import settings
from app.core.rls import apply_chat_rls, drop_chat_rls

revision: str = "b7c1d9e2f4a8"
down_revision: str | None = "01ef9a07c27d"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    drop_chat_rls(op.get_bind())
