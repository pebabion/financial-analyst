"""Stripe FC: provider column on enrollments; relax transactions.type

Revision ID: f2a7c9e1d3b5
Revises: e5f8a2c4b7d1
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f2a7c9e1d3b5"
down_revision: str | None = "e5f8a2c4b7d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Which aggregator owns this connection. server_default keeps every
    # pre-existing row valid as 'teller' (the #70 lesson: new scoping columns
    # must be born with correct values on legacy rows).
    op.add_column(
        "enrollments",
        sa.Column("provider", sa.String(), server_default="teller", nullable=False),
    )
    # Stripe FC transactions carry no type; Teller rows keep theirs.
    op.alter_column("transactions", "type", nullable=True)
    # FC link sessions require a Stripe Customer as account holder — one per user.
    op.add_column("users", sa.Column("stripe_customer_id", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "stripe_customer_id")
    op.alter_column("transactions", "type", nullable=False)
    op.drop_column("enrollments", "provider")
