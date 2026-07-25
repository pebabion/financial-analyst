"""Add plan and activity columns to users

Mirrors the verified Clerk plan and a coarse last-seen stamp onto ``users`` so
the code paths that run *without* a JWT — the daily balance-refresh sweep and
downgrade reconciliation — can tell a paying user from a churned one and an
active account from an abandoned one still accruing Stripe fees.

All three columns are nullable with no server default: every pre-existing row
keeps NULL, and NULL is read as "not Pro" / "dormant" (see
``app.core.entitlements.is_pro_plan``). Backfilling a default would be actively
wrong — it would mark every historical user as freshly active.

Revision ID: d3b8f6a1c250
Revises: b6f31a08cd47
Create Date: 2026-07-25
"""

import sqlalchemy as sa

from alembic import op

revision: str = "d3b8f6a1c250"
down_revision: str | None = "b6f31a08cd47"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("plan", sa.String(), nullable=True))
    op.add_column("users", sa.Column("plan_synced_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("last_active_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "last_active_at")
    op.drop_column("users", "plan_synced_at")
    op.drop_column("users", "plan")
