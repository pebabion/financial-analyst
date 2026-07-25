"""Re-apply chat RLS with an explicit enrollments column allowlist

⚠️  SECURITY SURFACE.

Two changes to how ``chat_readonly`` is granted, no policy changes — tenant
isolation is exactly as it was.

1. ``enrollments`` moves from a table-level grant to an explicit column list.
   A table-level grant hands every *future* column of that table to the
   agent's SQL tool automatically, and enrollments is where operational state
   (billing, sync bookkeeping) accumulates. Exposure is now opt-in.

2. ``_grant_statements`` revokes before granting, so ``EXPOSED_TABLES`` is
   authoritative rather than additive. Without this, tightening the allowlist
   would be a silent no-op on any database that already ran the older DDL —
   the wider grant would simply persist. A table-level ``REVOKE ALL`` clears
   column-level grants too, so the reset is complete.

Revision ID: b6f31a08cd47
Revises: f2a7c1d4e9b6
Create Date: 2026-07-25
"""

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "b6f31a08cd47"
down_revision: str | None = "f2a7c1d4e9b6"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    # The DDL is generated from the current code, so a downgrade re-applies the
    # same thing. Restoring the wider grant would need the old EXPOSED_TABLES,
    # which no longer exists in code.
    pass
