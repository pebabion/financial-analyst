"""What the chat role may read — the grant half of the RLS boundary.

Policies decide *which rows* ``chat_readonly`` sees; grants decide *which
columns*. The policies are covered by the agent's RLS tests; this file covers
the grants, and specifically the two ways they can silently go wrong:

- a new column on an allowlisted table becoming readable by default, and
- a tightened allowlist not actually tightening anything on a database that
  already ran the older DDL.
"""

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.core.rls import CHAT_ROLE, EXPOSED_TABLES, apply_chat_rls
from tests.conftest import engine


def _granted_columns(conn, table: str) -> set[str]:
    rows = conn.execute(
        text(
            "SELECT column_name FROM information_schema.column_privileges "
            "WHERE table_name = :t AND grantee = :g AND privilege_type = 'SELECT'"
        ),
        {"t": table, "g": CHAT_ROLE},
    )
    return {r[0] for r in rows}


def _all_columns(conn, table: str) -> set[str]:
    rows = conn.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
        {"t": table},
    )
    return {r[0] for r in rows}


@pytest.fixture
def conn(db):
    """A connection with the RLS DDL already applied (see conftest's db fixture)."""
    with engine.begin() as connection:
        yield connection


def test_enrollments_is_restricted_to_its_allowlisted_columns(conn):
    assert _granted_columns(conn, "enrollments") == EXPOSED_TABLES["enrollments"]


def test_enrollments_is_enumerated_rather_than_granted_wholesale(conn):
    """The property that makes exposure opt-in: because the entry is a set and
    not ``None``, a column added to this table later is invisible to the SQL
    tool until someone deliberately adds it here."""
    assert isinstance(EXPOSED_TABLES["enrollments"], set)
    assert EXPOSED_TABLES["enrollments"] < _all_columns(conn, "enrollments")


def test_billing_state_is_not_readable_by_the_agent(conn):
    """`transactions_subscribed` records whether we are paying Stripe to sync a
    connection. It is our billing plumbing, not the user's financial data —
    the agent has no question it could answer with it, and surfacing it in a
    chat answer would be confusing at best."""
    assert "transactions_subscribed" in _all_columns(conn, "enrollments")
    assert "transactions_subscribed" not in _granted_columns(conn, "enrollments")


@pytest.mark.parametrize("table", ["balances"])
def test_finance_tables_are_granted_in_full(conn, table):
    assert EXPOSED_TABLES[table] is None
    assert _granted_columns(conn, table) == _all_columns(conn, table)


def test_transaction_provider_identity_is_not_exposed_to_chat(conn):
    assert EXPOSED_TABLES["transactions"] is not None
    assert "provider_account_id" not in EXPOSED_TABLES["transactions"]


@pytest.mark.parametrize("table", ["accounts", "enrollments", "transactions"])
def test_enumerated_tables_grant_exactly_their_allowlist(conn, table):
    assert _granted_columns(conn, table) == EXPOSED_TABLES[table]


@pytest.mark.parametrize(
    "column",
    ["balance_refresh_requested_at", "transactions_refresh_requested_at"],
)
def test_sync_bookkeeping_is_not_readable_by_the_agent(conn, column):
    """These record when we last *asked* Stripe to refresh — our cost
    bookkeeping, not the user's financial data. The agent triggers refreshes
    through the backend's internal API, which enforces the TTL itself; letting
    it read the stamps would only invite it to reason about our billing."""
    assert column in _all_columns(conn, "accounts")
    assert column not in _granted_columns(conn, "accounts")


def test_supersession_bookkeeping_is_not_readable_by_the_agent(conn):
    operational = {
        "superseded_by_account_id",
        "superseded_at",
        "supersession_reason",
    }
    assert operational <= _all_columns(conn, "accounts")
    assert operational.isdisjoint(_granted_columns(conn, "accounts"))


@pytest.mark.parametrize("table", ["users", "llm_calls"])
def test_sensitive_tables_are_never_granted(conn, table):
    assert table not in EXPOSED_TABLES
    assert _granted_columns(conn, table) == set()


def test_reapplying_narrows_a_previously_wider_grant(conn):
    """The revoke-before-grant property.

    Simulates a database that ran the older, table-level DDL: re-running
    apply_chat_rls must *remove* the columns the allowlist no longer names. An
    additive DDL would leave the wide grant in place and this tightening would
    never reach production.
    """
    conn.execute(text(f"GRANT SELECT ON enrollments TO {CHAT_ROLE}"))
    assert _granted_columns(conn, "enrollments") == _all_columns(conn, "enrollments")

    apply_chat_rls(conn, settings.CHAT_DB_PASSWORD or None)

    assert _granted_columns(conn, "enrollments") == EXPOSED_TABLES["enrollments"]


def test_reapplying_is_idempotent(conn):
    apply_chat_rls(conn, settings.CHAT_DB_PASSWORD or None)
    apply_chat_rls(conn, settings.CHAT_DB_PASSWORD or None)
    assert _granted_columns(conn, "enrollments") == EXPOSED_TABLES["enrollments"]
