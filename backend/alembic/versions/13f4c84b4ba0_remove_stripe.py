"""Remove Stripe Financial Connections: wipe bank data, drop Stripe-only schema.

Stripe is being replaced by Plaid. Plaid cannot take over Stripe's bank
authorizations, so every connection has to be linked again; the existing bank
rows would have no provider behind them. Nobody uses the app yet, so the
decision (2026-12-04) is a clean slate: delete every connection, account,
balance, and transaction, then drop what only Stripe used.

Users are kept. Their plan and activity columns stay for the Plaid
downgrade/dormancy policy.

DESTRUCTIVE: ``downgrade`` restores the dropped schema, not the data.

Revision ID: 13f4c84b4ba0
Revises: c1f5b8d3e740
Create Date: 2026-12-04
"""

import sqlalchemy as sa

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "13f4c84b4ba0"
down_revision: str | None = "c1f5b8d3e740"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Children first. One DELETE per table: accounts reference each other
    # (superseded_by_account_id), which a single statement handles.
    for table in (
        "transactions",
        "balances",
        "provider_accounts",
        "accounts",
        "financial_connection_sessions",
        "enrollments",
    ):
        op.execute(f"DELETE FROM {table}")

    op.drop_index(
        op.f("ix_financial_connection_sessions_user_id"),
        table_name="financial_connection_sessions",
    )
    op.drop_table("financial_connection_sessions")
    op.drop_column("enrollments", "transactions_subscribed")
    op.drop_column("enrollments", "provider_authorization_id")
    op.drop_column("users", "stripe_customer_id")
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    op.add_column("users", sa.Column("stripe_customer_id", sa.String(), nullable=True))
    op.add_column("enrollments", sa.Column("provider_authorization_id", sa.String(), nullable=True))
    op.add_column(
        "enrollments",
        sa.Column(
            "transactions_subscribed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.create_table(
        "financial_connection_sessions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("enrollment_id", sa.String(), nullable=True),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "mode IN ('initial', 'reconnect', 'relink')",
            name="ck_financial_connection_sessions_mode",
        ),
        sa.ForeignKeyConstraint(["enrollment_id"], ["enrollments.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_financial_connection_sessions_user_id"),
        "financial_connection_sessions",
        ["user_id"],
        unique=False,
    )
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)
