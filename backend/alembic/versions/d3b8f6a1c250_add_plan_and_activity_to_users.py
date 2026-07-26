"""Add plan/activity columns to users and a balance-refresh stamp to accounts

Mirrors the verified Clerk plan and a coarse last-seen stamp onto ``users`` so
the code paths that run *without* a JWT — the daily balance-refresh sweep and
downgrade reconciliation — can tell a paying user from a churned one and an
active account from an abandoned one still accruing Stripe fees.

``accounts.balance_refresh_requested_at`` records when we last *asked* Stripe
to refresh a balance, as opposed to ``balances.updated_at`` which records when
an answer arrived. Refreshes are billed per call and answered asynchronously by
webhook, so without this an in-flight refresh still looks stale and every page
load bills another one.

All columns are nullable with no server default: every pre-existing row keeps
NULL, and NULL is read as "not Pro" / "dormant" / "never asked" (see
``app.core.entitlements.is_pro_plan``). Backfilling a default would be actively
wrong — it would mark every historical user as freshly active.

The chat-role RLS is re-applied at the end: `accounts` moves from a table-level
grant to an explicit column allowlist so the new bookkeeping column is not
exposed to the agent's SQL tool. A narrowing only; no policy changes.

Revision ID: d3b8f6a1c250
Revises: b6f31a08cd47
Create Date: 2026-07-25
"""

import sqlalchemy as sa

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "d3b8f6a1c250"
down_revision: str | None = "b6f31a08cd47"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("plan", sa.String(), nullable=True))
    op.add_column("users", sa.Column("plan_synced_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("last_active_at", sa.DateTime(), nullable=True))
    op.add_column(
        "accounts", sa.Column("balance_refresh_requested_at", sa.DateTime(), nullable=True)
    )
    # ⚠️ SECURITY SURFACE (a narrowing). `accounts` was granted to the chat role
    # wholesale, so the new bookkeeping column would have been readable by the
    # agent's SQL tool by default — the same trap enrollments hit in b6f31a08cd47.
    # EXPOSED_TABLES now enumerates accounts too; re-apply so the revoke-then-grant
    # actually narrows existing databases.
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    op.drop_column("accounts", "balance_refresh_requested_at")
    op.drop_column("users", "last_active_at")
    op.drop_column("users", "plan_synced_at")
    op.drop_column("users", "plan")
