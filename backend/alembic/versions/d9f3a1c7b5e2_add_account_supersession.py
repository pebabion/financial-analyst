"""Add auditable account supersession tombstones.

Revision ID: d9f3a1c7b5e2
Revises: c8e4f2a91b73
Create Date: 2026-07-26
"""

import sqlalchemy as sa

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "d9f3a1c7b5e2"
down_revision: str | None = "c8e4f2a91b73"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("superseded_by_account_id", sa.String(), nullable=True),
    )
    op.add_column(
        "accounts",
        sa.Column("superseded_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "accounts",
        sa.Column("supersession_reason", sa.String(), nullable=True),
    )
    op.create_foreign_key(
        "fk_accounts_superseded_by_account_id",
        "accounts",
        "accounts",
        ["superseded_by_account_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_accounts_not_self_superseded",
        "accounts",
        "superseded_by_account_id IS NULL OR superseded_by_account_id <> id",
    )
    op.create_index(
        op.f("ix_accounts_superseded_by_account_id"),
        "accounts",
        ["superseded_by_account_id"],
        unique=False,
    )

    # Supersession state is operational bookkeeping. Re-applying the explicit
    # grants keeps it hidden and updates policies to hide tombstones.
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    # These policies reference the column directly, so remove them before the
    # column and let apply_chat_rls recreate the pre-supersession variants.
    op.execute("DROP POLICY IF EXISTS chat_user_isolation ON transactions")
    op.execute("DROP POLICY IF EXISTS chat_user_isolation ON balances")
    op.execute("DROP POLICY IF EXISTS chat_user_isolation ON accounts")
    op.drop_index(op.f("ix_accounts_superseded_by_account_id"), table_name="accounts")
    op.drop_constraint("ck_accounts_not_self_superseded", "accounts", type_="check")
    op.drop_constraint(
        "fk_accounts_superseded_by_account_id",
        "accounts",
        type_="foreignkey",
    )
    op.drop_column("accounts", "supersession_reason")
    op.drop_column("accounts", "superseded_at")
    op.drop_column("accounts", "superseded_by_account_id")
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)
