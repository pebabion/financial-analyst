"""Lock the chat role out of in-query GUC writes (RLS tenant-identity fix)

Re-applies the chat RLS DDL, which now revokes set_config (and other
in-SELECT GUC-write / dynamic-SQL primitives) from PUBLIC in the app database.
Without this, model-authored SQL running as chat_readonly could rewrite
app.current_user_id / app.current_env mid-query and read another tenant's
rows or escalate sandbox->production. apply_chat_rls is idempotent, so this
simply brings existing databases up to the hardened policy.

Revision ID: c4d9f1a6b8e3
Revises: a8c3e5f7b9d1
Create Date: 2026-07-23
"""

from alembic import op
from app.core.config import settings
from app.core.rls import apply_chat_rls

revision: str = "c4d9f1a6b8e3"
down_revision: str | None = "a8c3e5f7b9d1"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Idempotent: re-runs the full chat RLS DDL, including the new REVOKEs.
    apply_chat_rls(op.get_bind(), settings.CHAT_DB_PASSWORD or None)


def downgrade() -> None:
    # Restore the pre-fix behavior: hand set_config back to PUBLIC. (The other
    # revoked functions are left restricted — they were never needed by the
    # chat role and PUBLIC's loss of them is harmless.)
    op.execute("GRANT EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) TO PUBLIC")
