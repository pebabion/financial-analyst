import datetime
import os
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import ensure_user_synced, get_auth_claims
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.rls import apply_chat_rls
from app.main import app
from app.models.banking import Account, Balance, Enrollment, ProviderAccount, Transaction
from app.models.user import User

TEST_USER_ID = "user_test123"

# Plaid fixtures live in their own module; importing them here shares them.
from tests.plaid_fixtures import plaid_mock, plaid_settings, pro  # noqa: E402, F401

# Use DATABASE_URL from env (CI), or fall back to local pgserver's .db_url
_db_url_file = os.path.join(os.path.dirname(__file__), "..", "..", ".db_url")
if os.environ.get("DATABASE_URL"):
    _test_db_url = os.environ["DATABASE_URL"]
elif os.path.exists(_db_url_file):
    with open(_db_url_file) as f:
        _base_url = f.read().strip()
    # Replace database name in URL (handles both socket and TCP URLs)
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
    """Create tables before each test, drop after.

    Tests build the schema from metadata rather than migrations, so the
    chat_readonly role grants and RLS policies are applied here explicitly
    (mirroring the b7c1d9e2f4a8 migration).
    """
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
def auth_claims() -> dict:
    """Verified Clerk claims injected into requests. Default: free user.

    Mutate in a test (e.g. ``auth_claims["pla"] = "u:pro"``) before making a
    request to run "as Pro". Shared by reference with the `client` override.
    """
    return {"sub": TEST_USER_ID}


@pytest.fixture
def client(db: Session, auth_claims: dict, monkeypatch) -> TestClient:
    def _override_db():
        try:
            yield db
        finally:
            pass

    # Background work (Plaid sync, webhooks) opens its own sessions; point
    # them at the test database, not the app's.
    import app.api.plaid as plaid_api
    import app.services.plaid_sync as plaid_sync

    monkeypatch.setattr(plaid_sync, "SessionLocal", TestSession)
    monkeypatch.setattr(plaid_api, "SessionLocal", TestSession)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[ensure_user_synced] = lambda: TEST_USER_ID
    app.dependency_overrides[get_auth_claims] = lambda: auth_claims

    yield TestClient(app)

    app.dependency_overrides.clear()


# ─── Data factories ────────────────────────────────────────────────
# Reusable builders so tests can seed users/enrollments/accounts without
# re-declaring column boilerplate per file.


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


@pytest.fixture
def user_factory(db: Session):
    """Create a `users` row. Defaults to the authenticated TEST_USER_ID."""

    def _make(
        user_id: str = TEST_USER_ID,
        *,
        email: str | None = None,
        name: str | None = None,
    ) -> User:
        user = User(
            id=user_id,
            email=email or f"{user_id}@test.dev",
            name=name,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return _make


@pytest.fixture
def enrollment_factory(db: Session):
    """Create an `enrollments` row for the test user."""
    counter = {"n": 0}

    def _make(
        *,
        user_id: str = TEST_USER_ID,
        institution_id: str = "inst_1",
        institution_name: str = "Test Bank",
        disconnected_at: datetime.datetime | None = None,
        id: str | None = None,
    ) -> Enrollment:
        counter["n"] += 1
        enr_id = id or f"enr_{counter['n']}"
        enrollment = Enrollment(
            id=enr_id,
            user_id=user_id,
            institution_id=institution_id,
            institution_name=institution_name,
            disconnected_at=disconnected_at,
        )
        db.add(enrollment)
        db.commit()
        db.refresh(enrollment)
        return enrollment

    return _make


@pytest.fixture
def account_factory(db: Session):
    """Create an `accounts` row (+ optional balance/transaction) for an enrollment."""
    counter = {"n": 0}

    def _make(
        enrollment: Enrollment,
        *,
        name: str = "Checking",
        type: str = "depository",
        subtype: str = "checking",
        currency: str = "USD",
        last_four: str = "1234",
        status: str = "open",
        id: str | None = None,
        with_balance: bool = False,
        with_transaction: bool = False,
    ) -> Account:
        counter["n"] += 1
        acc_id = id or f"acc_{counter['n']}"
        account = Account(
            id=acc_id,
            enrollment_id=enrollment.id,
            institution_id=enrollment.institution_id,
            institution_name=enrollment.institution_name,
            name=name,
            type=type,
            subtype=subtype,
            currency=currency,
            last_four=last_four,
            status=status,
            synced_at=_now(),
        )
        db.add(account)
        db.flush()
        db.add(
            ProviderAccount(
                id=acc_id,
                account_id=acc_id,
                status=status,
                is_current=True,
            )
        )
        db.flush()
        if with_balance:
            db.add(Balance(account_id=acc_id, available=1000.00, ledger=1050.00, updated_at=_now()))
        if with_transaction:
            # Shaped like real sync output: no type column, enrichment fields
            # NULL. Keep this faithful to what the provider sync writes —
            # divergent test fixtures are how the 2026-07 500 hid.
            db.add(
                Transaction(
                    id=f"txn_{acc_id}",
                    account_id=acc_id,
                    provider_account_id=acc_id,
                    date=datetime.date(2026, 3, 1),
                    description="COFFEE SHOP",
                    amount=-4.50,
                    status="posted",
                    category=None,
                    details=None,
                    synced_at=_now(),
                )
            )
        db.commit()
        db.refresh(account)
        return account

    return _make
