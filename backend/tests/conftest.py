import os
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import ensure_user_synced
from app.core.database import Base, get_db
from app.main import app

TEST_USER_ID = "user_test123"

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
    """Create tables before each test, drop after."""
    Base.metadata.create_all(bind=engine)
    session = TestSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db: Session) -> TestClient:
    def _override_db():
        try:
            yield db
        finally:
            pass

    def _override_auth():
        return TEST_USER_ID

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[ensure_user_synced] = _override_auth

    yield TestClient(app)

    app.dependency_overrides.clear()
