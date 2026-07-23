"""Daily Stripe balance-refresh job: scoping, isolation, safe defaults."""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

import app.services.stripe_refresh as refresh_module
from app.core.config import settings
from app.models.teller import Account, Enrollment
from app.services.stripe_refresh import refresh_all_stripe_balances
from tests.conftest import TEST_USER_ID, TestSession


@pytest.fixture(autouse=True)
def job_uses_test_db(monkeypatch):
    monkeypatch.setattr(refresh_module, "SessionLocal", TestSession)
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_x")


@pytest.fixture
def stripe_mock(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(refresh_module, "stripe_client", lambda: client)
    return client


def _seed(db, user_factory):
    """Three enrollments: active stripe, disconnected stripe, active teller."""
    user_factory(TEST_USER_ID)
    now = datetime.now(UTC)

    def add(enr_id, provider, account_id, disconnected=False):
        enrollment = Enrollment(
            id=enr_id,
            user_id=TEST_USER_ID,
            access_token="",
            institution_id="inst",
            institution_name="Bank",
            environment="sandbox",
            provider=provider,
            disconnected_at=now if disconnected else None,
        )
        db.add(enrollment)
        db.flush()
        db.add(
            Account(
                id=account_id,
                enrollment_id=enr_id,
                institution_id="inst",
                institution_name="Bank",
                name="Acct",
                type="cash",
                subtype="checking",
                currency="USD",
                last_four="0001",
                status="active",
                synced_at=now,
            )
        )

    add("fcsess_a", "stripe", "fca_active")
    add("fcsess_b", "stripe", "fca_gone", disconnected=True)
    add("enr_teller", "teller", "acc_teller")
    db.commit()


class TestRefreshAllStripeBalances:
    def test_refreshes_only_active_stripe_accounts(self, db, user_factory, stripe_mock):
        _seed(db, user_factory)
        count = refresh_all_stripe_balances()
        assert count == 1
        stripe_mock.v1.financial_connections.accounts.refresh.assert_called_once_with(
            "fca_active", params={"features": ["balance"]}
        )

    def test_one_failure_does_not_stop_the_rest(self, db, user_factory, stripe_mock):
        _seed(db, user_factory)
        # Second active stripe account; first refresh call blows up.
        enrollment = Enrollment(
            id="fcsess_c",
            user_id=TEST_USER_ID,
            access_token="",
            institution_id="inst",
            institution_name="Bank",
            environment="sandbox",
            provider="stripe",
        )
        db.add(enrollment)
        db.flush()
        db.add(
            Account(
                id="fca_second",
                enrollment_id="fcsess_c",
                institution_id="inst",
                institution_name="Bank",
                name="Acct2",
                type="cash",
                subtype="savings",
                currency="USD",
                last_four="0002",
                status="active",
                synced_at=datetime.now(UTC),
            )
        )
        db.commit()

        stripe_mock.v1.financial_connections.accounts.refresh.side_effect = [
            RuntimeError("boom"),
            None,
        ]
        count = refresh_all_stripe_balances()
        assert count == 1  # the survivor
        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 2

    def test_noop_when_stripe_unconfigured(self, db, user_factory, stripe_mock, monkeypatch):
        _seed(db, user_factory)
        monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()
