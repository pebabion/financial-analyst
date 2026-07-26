"""Agent test setup.

The database schema (tables, chat_readonly role, RLS policies) is owned by
backend/ — these tests import those modules directly from the sibling folder
(monorepo path import, test-only) so the agent is always exercised against the
real DDL rather than a copy that could drift.
"""

import datetime
import os
import re
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "backend"
sys.path.insert(0, str(_BACKEND_DIR))

from app.core.database import Base  # noqa: E402
from app.core.rls import apply_chat_rls  # noqa: E402
from app.models.banking import (  # noqa: E402
    Account,
    Balance,
    Enrollment,
    ProviderAccount,
    Transaction,
)
from app.models.user import User  # noqa: E402

from agent_graph.config import settings  # noqa: E402

TEST_USER_ID = "user_test123"
OTHER_USER_ID = "user_other456"

# Use DATABASE_URL from env (CI), or fall back to local pgserver's .db_url
_db_url_file = Path(__file__).resolve().parent.parent.parent / ".db_url"
if os.environ.get("DATABASE_URL"):
    _test_db_url = os.environ["DATABASE_URL"]
elif _db_url_file.exists():
    _base_url = _db_url_file.read_text().strip()
    _test_db_url = re.sub(r"/app(\b)", r"/app_test\1", _base_url)
else:
    _test_db_url = "postgresql://postgres:postgres@localhost:5432/app_test"

# Create test database if it doesn't exist (connect to 'postgres' db)
_admin_url = re.sub(r"/app_test(\b)", r"/postgres\1", _test_db_url)
_admin_engine = create_engine(_admin_url, isolation_level="AUTOCOMMIT")
with _admin_engine.connect() as conn:
    exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = 'app_test'")).scalar()
    if not exists:
        conn.execute(text("CREATE DATABASE app_test"))
_admin_engine.dispose()

engine = create_engine(_test_db_url)
TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def db():
    """Create tables + RLS before each test, drop after (mirrors backend tests)."""
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        apply_chat_rls(conn, settings.CHAT_DB_PASSWORD or None)
    session = TestSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def test_db_url() -> str:
    return _test_db_url


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


@pytest.fixture
def seed_user(db):
    """Insert a `users` row (defaults to the test user)."""

    def _make(user_id: str = TEST_USER_ID) -> None:
        db.add(User(id=user_id, email=f"{user_id}@test.dev"))
        db.commit()

    return _make


@pytest.fixture
def seed_finances(db):
    """One enrollment + account (+balance, +transactions) for a user."""
    counter = {"n": 0}

    def _make(
        user_id: str = TEST_USER_ID,
        *,
        disconnected: bool = False,
        transactions: list[tuple[str, float, str | None]] = (),
    ) -> Account:
        counter["n"] += 1
        n = counter["n"]
        enrollment = Enrollment(
            id=f"enr_{n}",
            user_id=user_id,
            institution_id="inst_1",
            institution_name="Test Bank",
            disconnected_at=_now() if disconnected else None,
        )
        account = Account(
            id=f"acc_{n}",
            enrollment_id=enrollment.id,
            institution_id="inst_1",
            institution_name="Test Bank",
            name="Checking",
            type="depository",
            subtype="checking",
            currency="USD",
            last_four="1234",
            status="open",
            synced_at=_now(),
        )
        db.add(enrollment)
        db.flush()
        db.add(account)
        db.flush()
        db.add(
            ProviderAccount(
                id=account.id,
                account_id=account.id,
                status=account.status,
                is_current=True,
            )
        )
        db.flush()
        db.add(Balance(account_id=account.id, available=1000.00, ledger=1050.00, updated_at=_now()))
        for i, (desc, amount, category) in enumerate(transactions):
            db.add(
                Transaction(
                    id=f"txn_{n}_{i}",
                    account_id=account.id,
                    provider_account_id=account.id,
                    date=datetime.date(2026, 6, 1 + i),
                    description=desc,
                    amount=amount,
                    status="posted",
                    category=category,
                    details=None,
                    synced_at=_now(),
                )
            )
        db.commit()
        return account

    return _make
