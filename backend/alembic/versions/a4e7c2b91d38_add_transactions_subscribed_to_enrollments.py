"""Add transactions_subscribed to enrollments

Tracks whether a connection's accounts are currently subscribed to Stripe
transaction refreshes — a recurring per-institution monthly charge. Downgrade
reconciliation turns it off; an upgrade turns it back on. Without the flag both
paths would have to re-issue the same Stripe calls on every sweep.

Defaults to true, which is correct for every existing row: accounts are
subscribed at link time by ``services/stripe_fc.complete_link_session``, and
nothing has ever unsubscribed them.

Revision ID: a4e7c2b91d38
Revises: d3b8f6a1c250
Create Date: 2026-07-25
"""

import sqlalchemy as sa

from alembic import op

revision: str = "a4e7c2b91d38"
down_revision: str | None = "d3b8f6a1c250"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "enrollments",
        sa.Column(
            "transactions_subscribed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("enrollments", "transactions_subscribed")
