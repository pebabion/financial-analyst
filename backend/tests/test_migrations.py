"""Migration-chain fidelity, on a dedicated database.

The rest of the suite builds its schema from ``Base.metadata.create_all``,
so nothing else verifies that the Alembic chain (what prod actually runs)
produces the same schema as the models — or that upgrades survive contact
with populated legacy rows (the #70 lesson, pointed forward).
"""

import re
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text

from alembic import command
from app.core.config import settings
from app.core.database import Base
from tests.conftest import _test_db_url

MIGRATION_DB = "app_migration_test"
PRE_CUTOVER_REV = "f2a7c9e1d3b5"  # last revision with teller_environment/access_token/type
PRE_STRIPE_REMOVAL_REV = "c1f5b8d3e740"  # last revision before bank data was wiped

# Tables owned by migrations for another service (no backend ORM model).
MIGRATION_OWNED_TABLES = {"llm_calls"}

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


@pytest.fixture
def migration_engine(monkeypatch):
    """A scratch database the Alembic chain runs against, dropped afterwards."""
    url = re.sub(r"/app_test(\b)", rf"/{MIGRATION_DB}\1", _test_db_url)
    admin_url = re.sub(rf"/{MIGRATION_DB}(\b)", r"/postgres\1", url)
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {MIGRATION_DB} (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {MIGRATION_DB}"))
    # alembic/env.py resolves its URL from settings at run time.
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    engine = create_engine(url)
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {MIGRATION_DB} (FORCE)"))
        admin.dispose()


def _drift(engine) -> list:
    with engine.connect() as conn:
        ctx = MigrationContext.configure(
            conn, opts={"compare_type": False, "compare_server_default": False}
        )
        diffs = compare_metadata(ctx, Base.metadata)
    return [d for d in diffs if not _touches_migration_owned(d)]


def _touches_migration_owned(diff) -> bool:
    entry = diff[0] if isinstance(diff, list) else diff
    for part in entry:
        table = getattr(part, "name", None) if hasattr(part, "columns") else None
        table = table or getattr(getattr(part, "table", None), "name", None)
        if table in MIGRATION_OWNED_TABLES:
            return True
    return False


def test_upgrade_head_matches_the_models(migration_engine):
    """`alembic upgrade head` must land on exactly the schema the ORM declares."""
    command.upgrade(_alembic_config(), "head")
    assert _drift(migration_engine) == []


def test_upgrade_head_is_idempotent_from_head(migration_engine):
    cfg = _alembic_config()
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # no-op re-run must not raise


def test_stable_link_migration_can_roll_back_and_reapply(migration_engine):
    """The reconnect cutover has an operational escape hatch without leaving
    grants or schema drift behind."""
    cfg = _alembic_config()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "a4e7c2b91d38")
    command.upgrade(cfg, "head")
    assert _drift(migration_engine) == []


def test_cutover_migrates_populated_legacy_rows(migration_engine):
    """Run the Stripe-native cutover over a DB holding real Teller-era rows."""
    cfg = _alembic_config()
    command.upgrade(cfg, PRE_CUTOVER_REV)

    with migration_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, name, teller_environment) "
                "VALUES ('user_legacy', 'legacy@test.dev', 'Legacy', 'production')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO enrollments (id, user_id, access_token, institution_id, "
                "institution_name, created_at, environment, provider) "
                "VALUES ('enr_legacy', 'user_legacy', 'token_teller_secret', 'chase', "
                "'Chase', now(), 'production', 'teller')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO accounts (id, enrollment_id, institution_id, institution_name, "
                "name, type, subtype, currency, last_four, status, synced_at) "
                "VALUES ('acc_legacy', 'enr_legacy', 'chase', 'Chase', 'Checking', "
                "'depository', 'checking', 'USD', '1234', 'open', now())"
            )
        )
        conn.execute(
            text(
                "INSERT INTO transactions (id, account_id, date, description, amount, "
                "status, type, category, synced_at) "
                "VALUES ('txn_legacy', 'acc_legacy', '2026-03-01', 'Coffee', -4.50, "
                "'posted', 'card_payment', 'food_and_drink', now())"
            )
        )

    command.upgrade(cfg, PRE_STRIPE_REMOVAL_REV)

    with migration_engine.connect() as conn:
        # The environment column (Teller-era `teller_environment`, renamed by the
        # cutover) was dropped entirely by the environment-teardown migration.
        user_cols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"
                )
            )
        }
        assert "environment" not in user_cols

        txn_cols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'transactions'"
                )
            )
        }
        assert "type" not in txn_cols
        enr_cols = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'enrollments'"
                )
            )
        }
        assert {"access_token", "provider", "environment"}.isdisjoint(enr_cols)

        # The rows themselves survived the column surgery.
        assert conn.execute(text("SELECT count(*) FROM transactions")).scalar() == 1
        assert conn.execute(text("SELECT count(*) FROM enrollments")).scalar() == 1
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == 1
        assert (
            conn.execute(
                text("SELECT provider_account_id FROM transactions WHERE id = 'txn_legacy'")
            ).scalar()
            == "acc_legacy"
        )
        assert (
            conn.execute(
                text(
                    "SELECT account_id FROM provider_accounts "
                    "WHERE id = 'acc_legacy' AND is_current"
                )
            ).scalar()
            == "acc_legacy"
        )

    # The Stripe removal (2026-12-04) wipes bank data on purpose: nobody used
    # the app yet and Plaid cannot reuse Stripe's authorizations. Users stay.
    command.upgrade(cfg, "head")
    with migration_engine.connect() as conn:
        for table in ("transactions", "balances", "provider_accounts", "accounts", "enrollments"):
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0, table
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == 1
        tables = {
            r[0]
            for r in conn.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
            )
        }
        assert "financial_connection_sessions" not in tables
        columns = {
            (r[0], r[1])
            for r in conn.execute(
                text(
                    "SELECT table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public'"
                )
            )
        }
        assert ("users", "stripe_customer_id") not in columns
        assert ("enrollments", "transactions_subscribed") not in columns
        assert ("enrollments", "provider_authorization_id") not in columns
