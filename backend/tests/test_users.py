"""Tests for /users/me — an AUTHENTICATED endpoint returning the real user.

It previously returned a hardcoded placeholder with no auth dependency,
which made it useless as a client-side connectivity/auth check (any token,
or none, got 200).
"""

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from tests.conftest import TEST_USER_ID


def test_returns_the_authenticated_user(client: TestClient, user_factory) -> None:
    user_factory(email="kelvin@example.com", name="Kelvin")
    response = client.get("/api/users/me")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == TEST_USER_ID
    assert data["email"] == "kelvin@example.com"
    assert data["name"] == "Kelvin"


def test_returns_identity_when_clerk_sync_missed(client: TestClient) -> None:
    """No users row (Clerk profile fetch failed): identity still returned."""
    response = client.get("/api/users/me")
    assert response.status_code == 200
    assert response.json()["id"] == TEST_USER_ID


def test_rejects_unauthenticated_requests(db) -> None:
    """Without the auth overrides, missing and garbage tokens get 401."""

    def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as anonymous:
            assert anonymous.get("/api/users/me").status_code == 401
            assert (
                anonymous.get(
                    "/api/users/me", headers={"Authorization": "Bearer not-a-real-token"}
                ).status_code
                == 401
            )
    finally:
        app.dependency_overrides.clear()
