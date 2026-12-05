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
enrollments, read from the ``app.current_user_id`` session variable the tool sets
per request.

Tables without a ``user_id`` column are scoped by walking the FK chain
(balances/transactions -> accounts -> enrollments) inside the policy's USING
expression.

The main application and maintenance worker connect as the table owner, which
RLS does not restrict, so their behavior is unchanged.

This module is the single source of truth for the DDL: the Alembic migration
applies it in real databases, and the test suite applies it after
``create_all`` (tests build the schema from metadata, not migrations).
"""

from sqlalchemy import text
from sqlalchemy.engine import Connection

CHAT_ROLE = "chat_readonly"

# RLS keys off the app.current_user_id session GUC, which the SQL tool sets per
# request with a `SET LOCAL` *command* (out of band, not part of the model's
# query). The tenant boundary therefore depends on the chat role having no way
# to write that GUC from inside a SELECT: otherwise model-authored SQL could
# reassign its own identity mid-query
# (`WITH p AS (SELECT set_config('app.current_user_id', '<victim>', true))
# SELECT ... FROM transactions, p` — the CTE runs before the table scan, so RLS
# then evaluates against the attacker-chosen id, a cross-tenant read). `SET`/
# `SET LOCAL` are statements the tool's
# single-SELECT validator rejects and cannot be nested in a CTE, so the only
# in-SELECT GUC-write primitives are these functions — revoked from PUBLIC in
# the app database below. Superuser owners are unaffected and keep set_config
# (the app/migrations connect as owner). Guarded so a build without a given
# function (no libxml, no dblink) is simply skipped.
_DANGEROUS_FUNCTION_SIGNATURES = [
    "pg_catalog.set_config(text, text, boolean)",
    "pg_catalog.query_to_xml(text, boolean, boolean, text)",
    "pg_catalog.query_to_xml_and_xmlschema(text, boolean, boolean, text)",
    "pg_catalog.query_to_xmlschema(text, boolean, boolean, text)",
    "public.dblink(text, text)",
    "public.dblink(text)",
]

_USER = "current_setting('app.current_user_id', true)"

# An enrollment is visible when it belongs to the current user and is still
# connected.
_ENROLLMENT_PREDICATE = f"""
    enrollments.user_id = {_USER}
    AND enrollments.disconnected_at IS NULL
"""

# The exact tables/columns the chat_readonly role may read. This is both the
# security allowlist (the GRANT statements below are derived from it) and the
# source of truth the agent's prompt schema is tested against
# (agent drift-lock tests). ``None`` means all columns of the table; a set
# restricts to those columns. The users table remains absent entirely.
#
# Enrollments is column-restricted rather than granted wholesale. The
# Teller-era `access_token` is long gone, but the table is where operational
# state accumulates (billing, sync bookkeeping), and a table-level grant hands
# every future column of it to the agent by default. An explicit list makes
# exposure opt-in: a new column stays invisible to the SQL tool until someone
# adds it here, and the agent's prompt/grant drift-lock says so out loud.
EXPOSED_TABLES: dict[str, set[str] | None] = {
    # Also enumerated, for the same reason as enrollments: accounts carries
    # sync bookkeeping (balance_refresh_requested_at /
    # transactions_refresh_requested_at — when we last *asked* the bank-data
    # provider to refresh) that is ours, not the user's financial data. The agent has no
    # question it could answer with it, and it triggers refreshes through the
    # backend's internal API rather than by reading these stamps.
    "accounts": {
        "id",
        "enrollment_id",
        "institution_id",
        "institution_name",
        "name",
        "type",
        "subtype",
        "currency",
        "last_four",
        "status",
        "synced_at",
    },
    "balances": None,
    "transactions": {
        "id",
        "account_id",
        "date",
        "description",
        "amount",
        "status",
        "category",
        "details",
        "synced_at",
    },
    "enrollments": {
        "id",
        "user_id",
        "institution_id",
        "institution_name",
        "created_at",
        "disconnected_at",
    },
}


def _grant_statements() -> list[str]:
    """Build REVOKE+GRANT SELECT statements from EXPOSED_TABLES.

    Revoking first is what makes the allowlist authoritative rather than
    additive: without it, tightening the list would leave the older, wider
    grant in place on every database that already ran this DDL. A table-level
    ``REVOKE ALL`` also clears column-level grants, so this fully resets the
    role's privileges on each run.
    """
    tables = sorted(EXPOSED_TABLES)
    stmts = [f"REVOKE ALL PRIVILEGES ON {', '.join(tables)} FROM {CHAT_ROLE}"]
    full = sorted(t for t, cols in EXPOSED_TABLES.items() if cols is None)
    if full:
        stmts.append(f"GRANT SELECT ON {', '.join(full)} TO {CHAT_ROLE}")
    for table, cols in sorted(EXPOSED_TABLES.items()):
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
    # SELECT grants derived from EXPOSED_TABLES — full-table only where marked
    # and otherwise column-restricted (no provider or billing state). Revokes
    # first, so the allowlist is authoritative on re-run.
    # The users and llm_calls tables get no grant at all.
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
        accounts.superseded_by_account_id IS NULL
        AND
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
    # ── Close the in-SELECT identity-reassignment vector ──
    # Revoke from PUBLIC (this database) every function that could write a GUC
    # or execute arbitrary SQL as the calling role from inside a SELECT. The
    # tool sets identity with a `SET LOCAL` command, which the model's query
    # can never reach; with these functions gone, neither can it. Guarded so a
    # function absent from this build is skipped rather than erroring.
    f"""
    DO $$
    DECLARE sig text;
    BEGIN
        FOREACH sig IN ARRAY ARRAY[
            {", ".join(f"'{s}'" for s in _DANGEROUS_FUNCTION_SIGNATURES)}
        ]
        LOOP
            BEGIN
                EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', sig);
            EXCEPTION WHEN undefined_function OR undefined_object THEN
                NULL;  -- not present in this build; nothing to revoke
            END;
        END LOOP;
    END
    $$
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

    Historical migrations import this current function. During a replay, the
    supersession column does not exist until the newest migration, so the
    policy predicate is replaced with ``TRUE`` until that migration reapplies
    the final policy.
    """
    has_supersession = bool(
        conn.execute(
            text(
                "SELECT EXISTS ("
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = 'public' "
                "AND table_name = 'accounts' "
                "AND column_name = 'superseded_by_account_id'"
                ")"
            )
        ).scalar()
    )
    for stmt in RLS_STATEMENTS:
        compatible_stmt = stmt.replace(
            "accounts.superseded_by_account_id IS NULL",
            "accounts.superseded_by_account_id IS NULL" if has_supersession else "TRUE",
        )
        conn.execute(text(compatible_stmt))
    if login_password:
        # DDL can't bind params; escape the single-quote and inline the literal.
        escaped = login_password.replace("'", "''")
        conn.execute(text(f"ALTER ROLE {CHAT_ROLE} PASSWORD '{escaped}'"))


def drop_chat_rls(conn: Connection) -> None:
    """Remove the RLS policies and grants (the role itself is left in place)."""
    for stmt in RLS_DROP_STATEMENTS:
        conn.execute(text(stmt))
