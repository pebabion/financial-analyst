"""Stripe-native remodel: drop Teller columns, rename environment

Revision ID: a8c3e5f7b9d1
Revises: f2a7c9e1d3b5
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a8c3e5f7b9d1"
down_revision: str | None = "f2a7c9e1d3b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Teller is gone (service shut down; no data to preserve). Enrollments
    # lose the Teller access token — which also means the table no longer
    # needs a restricted column list in RLS — and the transition-era
    # provider flag. Transactions lose Teller's type (Stripe has none).
    op.drop_column("enrollments", "access_token")
    op.drop_column("enrollments", "provider")
    op.drop_column("transactions", "type")
    # The Demo/Live environment is a product concept, not Teller plumbing;
    # rename the column to match (values unchanged: sandbox|production).
    op.alter_column("users", "teller_environment", new_column_name="environment")


def downgrade() -> None:
    op.alter_column("users", "environment", new_column_name="teller_environment")
    op.add_column(
        "transactions", sa.Column("type", sa.String(), nullable=True)
    )
    op.add_column(
        "enrollments",
        sa.Column("provider", sa.String(), server_default="teller", nullable=False),
    )
    op.add_column(
        "enrollments",
        sa.Column("access_token", sa.String(), server_default="", nullable=False),
    )
