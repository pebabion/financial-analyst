"""Add stable app accounts and replaceable Stripe provider links.

Revision ID: c8e4f2a91b73
Revises: a4e7c2b91d38
Create Date: 2026-07-26
"""

import sqlalchemy as sa

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "c8e4f2a91b73"
down_revision: str | None = "a4e7c2b91d38"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "enrollments",
        sa.Column("provider_authorization_id", sa.String(), nullable=True),
    )

    op.create_table(
        "provider_accounts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("account_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_provider_accounts_current_account",
        "provider_accounts",
        ["account_id"],
        unique=True,
        postgresql_where=sa.text("is_current"),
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

    # Existing ids came directly from Stripe. Treat those as the first provider
    # links while retaining them as opaque stable app ids from this point on.
    op.execute(
        """
        INSERT INTO provider_accounts (id, account_id, status, is_current, created_at)
        SELECT id, id, status, true, synced_at
        FROM accounts
        """
    )
    op.execute(
        """
        INSERT INTO financial_connection_sessions
            (id, user_id, enrollment_id, mode, created_at, completed_at)
        SELECT id, user_id, id, 'initial', created_at, created_at
        FROM enrollments
        WHERE id LIKE 'fcsess_%'
        """
    )

    op.add_column(
        "transactions",
        sa.Column("provider_account_id", sa.String(), nullable=True),
    )
    op.execute("UPDATE transactions SET provider_account_id = account_id")
    op.alter_column("transactions", "provider_account_id", nullable=False)
    op.create_foreign_key(
        "fk_transactions_provider_account_id",
        "transactions",
        "provider_accounts",
        ["provider_account_id"],
        ["id"],
    )
    op.create_index(
        op.f("ix_transactions_provider_account_id"),
        "transactions",
        ["provider_account_id"],
        unique=False,
    )

    # ``provider_account_id`` is operational bookkeeping. Transactions used to
    # have a table-wide chat grant, so re-apply the new explicit allowlist.
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    op.drop_index(op.f("ix_transactions_provider_account_id"), table_name="transactions")
    op.drop_constraint(
        "fk_transactions_provider_account_id",
        "transactions",
        type_="foreignkey",
    )
    op.drop_column("transactions", "provider_account_id")
    op.drop_index(
        op.f("ix_financial_connection_sessions_user_id"),
        table_name="financial_connection_sessions",
    )
    op.drop_table("financial_connection_sessions")
    op.drop_index("uq_provider_accounts_current_account", table_name="provider_accounts")
    op.drop_table("provider_accounts")
    op.drop_column("enrollments", "provider_authorization_id")
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)
