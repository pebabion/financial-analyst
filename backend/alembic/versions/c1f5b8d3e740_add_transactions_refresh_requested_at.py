"""Add the transaction-refresh ask-clock to accounts.

Pairs with ``balance_refresh_requested_at``: records when we last asked Stripe
to refresh an account's transaction feed, so a user-initiated refresh (the chat
assistant's ``refresh_bank_data`` tool) cannot bill the same account twice
inside the TTL.

Revision ID: c1f5b8d3e740
Revises: d9f3a1c7b5e2
Create Date: 2026-07-30
"""

import sqlalchemy as sa

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "c1f5b8d3e740"
down_revision: str | None = "d9f3a1c7b5e2"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("transactions_refresh_requested_at", sa.DateTime(), nullable=True),
    )
    # Cost bookkeeping, not the user's financial data. `accounts` is granted by
    # explicit column list, so re-applying keeps the new column invisible to
    # the agent's chat_readonly role (test_chat_grants locks this).
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    op.drop_column("accounts", "transactions_refresh_requested_at")
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)
