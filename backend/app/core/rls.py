"""Row-level security setup for the chat agent's SQL tool.

The agent's ``execute_postgres_sql_query`` tool connects to Postgres **as** the
``chat_readonly`` role — a dedicated, unprivileged LOGIN role (not a superuser,
not the table owner, ``NOBYPASSRLS``) with its own connection pool. This is the
security boundary: because the tool's session user *is* this restricted role,
injected SQL cannot escalate back to a privileged role (``SET ROLE postgres``
fails — the role isn't a member of any superuser), and RLS + column grants are
enforced by Postgres rather than by the query text.

The role has SELECT only on the tables/columns below — ``enrollments.access_token``
is never granted — and RLS policies scope every row to the current user's active
enrollments in their current environment, read from the ``app.current_user_id`` /
``app.current_env`` session variables the tool sets per request.

Tables without a ``user_id`` column are scoped by walking the FK chain
(balances/transactions -> accounts -> enrollments) inside the policy's USING
expression.

The main application and the ARQ worker connect as the table owner, which
RLS does not restrict, so their behavior is unchanged.

This module is the single source of truth for the DDL: the Alembic migration
applies it in real databases, and the test suite applies it after
``create_all`` (tests build the schema from metadata, not migrations).
"""

from sqlalchemy import text
from sqlalchemy.engine import Connection

CHAT_ROLE = "chat_readonly"

_USER = "current_setting('app.current_user_id', true)"
_ENV = "current_setting('app.current_env', true)"

# An enrollment is visible when it belongs to the current user, is still
# connected, and is in the user's active environment.
_ENROLLMENT_PREDICATE = f"""
    enrollments.user_id = {_USER}
    AND enrollments.disconnected_at IS NULL
    AND enrollments.environment = {_ENV}
"""

# The exact tables/columns the chat_readonly role may read. This is both the
# security allowlist (the GRANT statements below are derived from it) and the
# source of truth the agent's prompt schema is tested against
# (tests/test_chat.py::test_prompt_schema_matches_grants). ``None`` means all
# columns of the table; a set restricts to those columns. access_token is
# deliberately absent from enrollments, and the users table is absent entirely.
EXPOSED_TABLES: dict[str, set[str] | None] = {
    "accounts": None,
    "balances": None,
    "transactions": None,
    "enrollments": {
        "id",
        "user_id",
        "institution_id",
        "institution_name",
        "environment",
        "created_at",
        "disconnected_at",
    },
}


def _grant_statements() -> list[str]:
    """Build GRANT SELECT statements from EXPOSED_TABLES (full-table + per-column)."""
    full = sorted(t for t, cols in EXPOSED_TABLES.items() if cols is None)
    stmts = [f"GRANT SELECT ON {', '.join(full)} TO {CHAT_ROLE}"]
    for table, cols in EXPOSED_TABLES.items():
        if cols is not None:
            stmts.append(f"GRANT SELECT ({', '.join(sorted(cols))}) ON {table} TO {CHAT_ROLE}")
    return stmts


RLS_STATEMENTS: list[str] = [
    # Cluster-level role; may already exist (roles survive test DB drops).
    f"""
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{CHAT_ROLE}') THEN
            CREATE ROLE {CHAT_ROLE};
        END IF;
    END
    $$
    """,
    # The security boundary: a login role that can never become privileged.
    # Applied on every run so an older NOLOGIN version of the role is upgraded.
    f"ALTER ROLE {CHAT_ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS INHERIT",
    f"GRANT USAGE ON SCHEMA public TO {CHAT_ROLE}",
    # SELECT grants derived from EXPOSED_TABLES — full-table for accounts/
    # balances/transactions, column-restricted for enrollments (never
    # access_token). The users table gets no grant at all.
    *_grant_statements(),
    "ALTER TABLE enrollments ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE accounts ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE balances ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE transactions ENABLE ROW LEVEL SECURITY",
    # Drop-before-create so the whole DDL is safely re-runnable.
    "DROP POLICY IF EXISTS chat_user_isolation ON enrollments",
    "DROP POLICY IF EXISTS chat_user_isolation ON accounts",
    "DROP POLICY IF EXISTS chat_user_isolation ON balances",
    "DROP POLICY IF EXISTS chat_user_isolation ON transactions",
    f"""
    CREATE POLICY chat_user_isolation ON enrollments FOR SELECT TO {CHAT_ROLE}
    USING ({_ENROLLMENT_PREDICATE})
    """,
    f"""
    CREATE POLICY chat_user_isolation ON accounts FOR SELECT TO {CHAT_ROLE}
    USING (
        EXISTS (
            SELECT 1 FROM enrollments
            WHERE enrollments.id = accounts.enrollment_id
            AND {_ENROLLMENT_PREDICATE}
        )
    )
    """,
    f"""
    CREATE POLICY chat_user_isolation ON balances FOR SELECT TO {CHAT_ROLE}
    USING (
        EXISTS (
            SELECT 1 FROM accounts
            JOIN enrollments ON enrollments.id = accounts.enrollment_id
            WHERE accounts.id = balances.account_id
            AND {_ENROLLMENT_PREDICATE}
        )
    )
    """,
    f"""
    CREATE POLICY chat_user_isolation ON transactions FOR SELECT TO {CHAT_ROLE}
    USING (
        EXISTS (
            SELECT 1 FROM accounts
            JOIN enrollments ON enrollments.id = accounts.enrollment_id
            WHERE accounts.id = transactions.account_id
            AND {_ENROLLMENT_PREDICATE}
        )
    )
    """,
]

RLS_DROP_STATEMENTS: list[str] = [
    "DROP POLICY IF EXISTS chat_user_isolation ON transactions",
    "DROP POLICY IF EXISTS chat_user_isolation ON balances",
    "DROP POLICY IF EXISTS chat_user_isolation ON accounts",
    "DROP POLICY IF EXISTS chat_user_isolation ON enrollments",
    "ALTER TABLE transactions DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE balances DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE accounts DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE enrollments DISABLE ROW LEVEL SECURITY",
    f"REVOKE ALL ON accounts, balances, transactions, enrollments FROM {CHAT_ROLE}",
    f"REVOKE USAGE ON SCHEMA public FROM {CHAT_ROLE}",
]


def apply_chat_rls(conn: Connection, login_password: str | None = None) -> None:
    """Create the chat role, grants, and RLS policies (idempotent role check).

    ``login_password`` sets the role's password where Postgres requires one
    (prod); leave it ``None`` under local trust/peer auth.
    """
    for stmt in RLS_STATEMENTS:
        conn.execute(text(stmt))
    if login_password:
        # DDL can't bind params; escape the single-quote and inline the literal.
        escaped = login_password.replace("'", "''")
        conn.execute(text(f"ALTER ROLE {CHAT_ROLE} PASSWORD '{escaped}'"))


def drop_chat_rls(conn: Connection) -> None:
    """Remove the RLS policies and grants (the role itself is left in place)."""
    for stmt in RLS_DROP_STATEMENTS:
        conn.execute(text(stmt))
