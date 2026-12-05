"""The internal refresh API: who may call it, and what it does when they do.

This is a non-Clerk authenticated route (a security surface). The auth matrix
below is the point of the file. Until Plaid refresh is built, the route
reports every refresh as unavailable.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import get_db
from app.core.internal_auth import INTERNAL_TOKEN_HEADER
from app.main import app
from app.models.banking import Account, Enrollment, ProviderAccount
from tests.conftest import TEST_USER_ID

_TOKEN = "internal-secret-for-tests"
_URL = "/internal/refresh"


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", _TOKEN)


@pytest.fixture
def internal_client(db):
    """A client with NO Clerk auth overrides — this route must not need them."""

    def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def linked_account(db, user_factory):
    """A Pro user with one live account."""

    def _make(user_id: str = TEST_USER_ID) -> str:
        now = datetime.now(UTC)
        user = user_factory(user_id, email=f"{user_id}@test.com")
        user.plan = "pro"
        user.last_active_at = now
        db.add(
            Enrollment(
                id=f"enr_{user_id}",
                user_id=user_id,
                institution_id="inst",
                institution_name="Bank",
            )
        )
        db.flush()
        db.add(
            Account(
                id=f"acc_{user_id}",
                enrollment_id=f"enr_{user_id}",
                institution_id="inst",
                institution_name="Bank",
                name="Checking",
                type="cash",
                subtype="checking",
                currency="USD",
                last_four="1234",
                status="active",
                synced_at=now - timedelta(days=3),
            )
        )
        db.flush()
        db.add(
            ProviderAccount(
                id=f"fca_{user_id}",
                account_id=f"acc_{user_id}",
                status="active",
                is_current=True,
            )
        )
        db.commit()
        return f"fca_{user_id}"

    return _make


class TestInternalAuth:
    def test_accepts_the_configured_token(self, internal_client, linked_account):
        linked_account()
        response = internal_client.post(
            _URL, json={"user_id": TEST_USER_ID}, headers={INTERNAL_TOKEN_HEADER: _TOKEN}
        )
        assert response.status_code == 200

    def test_rejects_a_missing_token(self, internal_client, linked_account):
        linked_account()
        response = internal_client.post(_URL, json={"user_id": TEST_USER_ID})
        assert response.status_code == 401

    def test_rejects_a_wrong_token(self, internal_client, linked_account):
        linked_account()
        response = internal_client.post(
            _URL, json={"user_id": TEST_USER_ID}, headers={INTERNAL_TOKEN_HEADER: "nope"}
        )
        assert response.status_code == 401

    @pytest.mark.parametrize("presented", ["", _TOKEN, "anything"])
    def test_an_unconfigured_secret_disables_the_route_rather_than_opening_it(
        self, internal_client, linked_account, monkeypatch, presented
    ):
        """The failure mode this endpoint most needs to get right: with a plain
        equality check against an unset config value, an empty header would
        authenticate. Unconfigured must mean closed, for every input."""
        linked_account()
        monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", "")

        response = internal_client.post(
            _URL, json={"user_id": TEST_USER_ID}, headers={INTERNAL_TOKEN_HEADER: presented}
        )

        assert response.status_code == 503

    def test_authentication_is_checked_before_the_body_is_trusted(self, internal_client):
        """An unauthenticated caller must not be able to tell a valid user id
        from an invalid one, so auth has to fail before validation."""
        response = internal_client.post(_URL, json={"nonsense": True})
        assert response.status_code == 401

    def test_the_route_is_absent_from_the_public_openapi_document(self, internal_client):
        schema = internal_client.get("/api/openapi.json").json()
        assert _URL not in schema["paths"]

    def test_it_is_not_reachable_under_the_api_prefix(self, internal_client, linked_account):
        """Caddy proxies /api/* to the backend; this route must not be there."""
        linked_account()
        response = internal_client.post(
            f"/api{_URL}", json={"user_id": TEST_USER_ID}, headers={INTERNAL_TOKEN_HEADER: _TOKEN}
        )
        assert response.status_code == 404


class TestRefreshEndpoint:
    def _post(self, client, user_id=TEST_USER_ID):
        return client.post(_URL, json={"user_id": user_id}, headers={INTERNAL_TOKEN_HEADER: _TOKEN})

    def test_reports_the_provider_as_unavailable(self, internal_client, linked_account):
        """No provider can be asked yet; the agent must say so, not imply a refresh."""
        linked_account()

        body = self._post(internal_client).json()

        assert body == {
            "accounts": 1,
            "balances_requested": 0,
            "transactions_requested": 0,
            "retry_after_minutes": None,
            "provider_configured": False,
        }

    def test_counts_only_the_named_users_accounts(self, internal_client, linked_account):
        linked_account(TEST_USER_ID)
        linked_account("user_other")

        assert self._post(internal_client, TEST_USER_ID).json()["accounts"] == 1

    def test_an_unknown_user_is_not_an_error(self, internal_client):
        body = self._post(internal_client, "user_never_seen").json()

        assert body["accounts"] == 0
        assert body["balances_requested"] == 0

    def test_an_empty_user_id_is_rejected(self, internal_client):
        response = internal_client.post(
            _URL, json={"user_id": ""}, headers={INTERNAL_TOKEN_HEADER: _TOKEN}
        )
        assert response.status_code == 422
