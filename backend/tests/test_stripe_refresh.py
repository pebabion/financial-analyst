"""Balance-refresh scoping: who we spend a billed Stripe call on, and who we don't.

Stripe bills balances per API call, so every assertion here is a cost
assertion. The dangerous direction is a refresh we should not have made — for
a free user, a dormant one, or a balance that was already fresh.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

import app.services.stripe_refresh as refresh_module
from app.core.config import settings
from app.models.banking import Account, Balance, Enrollment
from app.services.stripe_refresh import (
    ACTIVE_WITHIN,
    BALANCE_TTL,
    refresh_all_stripe_balances,
    refresh_balances_if_stale,
)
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


def _refreshed(stripe_mock) -> set[str]:
    """Account ids we actually paid Stripe to refresh."""
    calls = stripe_mock.v1.financial_connections.accounts.refresh.call_args_list
    return {call.args[0] for call in calls}


@pytest.fixture
def seed(db, user_factory):
    """Build a user with accounts in a given plan/activity/freshness state."""
    counter = {"n": 0}

    def _make(
        user_id=TEST_USER_ID,
        *,
        plan="pro",
        last_active_ago=timedelta(minutes=5),
        balance_age=None,
        requested_ago=None,
        disconnected=False,
        accounts=1,
    ) -> list[str]:
        now = datetime.now(UTC)
        user = user_factory(user_id, email=f"{user_id}@test.com")
        user.plan = plan
        user.last_active_at = None if last_active_ago is None else now - last_active_ago

        counter["n"] += 1
        enr_id = f"fcsess_{counter['n']}"
        db.add(
            Enrollment(
                id=enr_id,
                user_id=user_id,
                institution_id="inst",
                institution_name="Bank",
                disconnected_at=now if disconnected else None,
            )
        )
        db.flush()

        ids = []
        for i in range(accounts):
            account_id = f"fca_{counter['n']}_{i}"
            ids.append(account_id)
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
                    last_four=f"{i:04d}",
                    status="active",
                    synced_at=now,
                    balance_refresh_requested_at=(
                        None if requested_ago is None else now - requested_ago
                    ),
                )
            )
            if balance_age is not None:
                db.add(
                    Balance(
                        account_id=account_id,
                        available=100,
                        ledger=100,
                        updated_at=now - balance_age,
                    )
                )
        db.commit()
        return ids

    return _make


# ─── The sweep ─────────────────────────────────────────────────────


class TestSweep:
    def test_refreshes_active_pro_user_with_stale_balance(self, seed, stripe_mock):
        ids = seed(balance_age=BALANCE_TTL + timedelta(hours=1))
        assert refresh_all_stripe_balances() == 1
        assert _refreshed(stripe_mock) == set(ids)

    def test_refreshes_account_that_has_no_balance_row_yet(self, seed, stripe_mock):
        """A never-synced account is maximally stale, not skipped."""
        ids = seed(balance_age=None)
        assert refresh_all_stripe_balances() == 1
        assert _refreshed(stripe_mock) == set(ids)

    def test_skips_fresh_balances(self, seed, stripe_mock):
        seed(balance_age=timedelta(hours=1))
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_skips_free_users(self, seed, stripe_mock):
        """The free tier is frozen data — that is what makes it free to serve."""
        seed(plan="free", balance_age=BALANCE_TTL * 10)
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_skips_never_synced_plan(self, seed, stripe_mock):
        """NULL plan (every row predating the column) must fail closed."""
        seed(plan=None, balance_age=BALANCE_TTL * 10)
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_skips_dormant_users(self, seed, stripe_mock):
        """The original bug: an abandoned account billed us daily, forever."""
        seed(last_active_ago=ACTIVE_WITHIN + timedelta(days=1), balance_age=BALANCE_TTL * 10)
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_skips_users_never_seen(self, seed, stripe_mock):
        """NULL last_active_at means dormant, never 'just now'."""
        seed(last_active_ago=None, balance_age=BALANCE_TTL * 10)
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_skips_disconnected_enrollments(self, seed, stripe_mock):
        seed(disconnected=True, balance_age=BALANCE_TTL * 10)
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_refreshes_only_the_eligible_users_in_a_mixed_population(self, seed, stripe_mock):
        stale = BALANCE_TTL * 10
        eligible = seed("user_pro_active", balance_age=stale)
        seed("user_free", plan="free", balance_age=stale)
        seed("user_dormant", last_active_ago=ACTIVE_WITHIN * 2, balance_age=stale)
        seed("user_fresh", balance_age=timedelta(minutes=1))

        assert refresh_all_stripe_balances() == 1
        assert _refreshed(stripe_mock) == set(eligible)

    def test_one_failure_does_not_stop_the_rest(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2, accounts=2)
        stripe_mock.v1.financial_connections.accounts.refresh.side_effect = [
            RuntimeError("boom"),
            None,
        ]
        assert refresh_all_stripe_balances() == 1  # the survivor
        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 2

    def test_noop_when_stripe_unconfigured(self, seed, stripe_mock, monkeypatch):
        seed(balance_age=BALANCE_TTL * 2)
        monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
        assert refresh_all_stripe_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()


# ─── The lazy path ─────────────────────────────────────────────────


class TestRefreshIfStale:
    def test_refreshes_the_requesting_user(self, seed, stripe_mock):
        ids = seed(balance_age=BALANCE_TTL * 2)
        assert refresh_balances_if_stale(TEST_USER_ID) == 1
        assert _refreshed(stripe_mock) == set(ids)

    def test_never_touches_another_users_accounts(self, seed, stripe_mock):
        mine = seed(TEST_USER_ID, balance_age=BALANCE_TTL * 2)
        seed("user_other", balance_age=BALANCE_TTL * 2)
        assert refresh_balances_if_stale(TEST_USER_ID) == 1
        assert _refreshed(stripe_mock) == set(mine)

    def test_skips_fresh_balances(self, seed, stripe_mock):
        seed(balance_age=timedelta(hours=1))
        assert refresh_balances_if_stale(TEST_USER_ID) == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_skips_free_users(self, seed, stripe_mock):
        seed(plan="free", balance_age=BALANCE_TTL * 2)
        assert refresh_balances_if_stale(TEST_USER_ID) == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_ignores_dormancy(self, seed, stripe_mock):
        """Opening the dashboard *is* activity — the cutoff is for the sweep,
        which has no such signal."""
        ids = seed(last_active_ago=ACTIVE_WITHIN * 10, balance_age=BALANCE_TTL * 2)
        assert refresh_balances_if_stale(TEST_USER_ID) == 1
        assert _refreshed(stripe_mock) == set(ids)

    def test_noop_for_user_without_accounts(self, db, stripe_mock):
        assert refresh_balances_if_stale("user_nobody") == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_noop_when_stripe_unconfigured(self, seed, stripe_mock, monkeypatch):
        seed(balance_age=BALANCE_TTL * 2)
        monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
        assert refresh_balances_if_stale(TEST_USER_ID) == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()


# ─── Endpoint wiring ───────────────────────────────────────────────


class TestDashboardReadTriggersRefresh:
    """The lazy path only works if the read endpoint actually schedules it."""

    def test_balances_read_refreshes_stale_accounts(self, client, seed, stripe_mock):
        ids = seed(balance_age=BALANCE_TTL * 2)

        assert client.get("/api/banking/balances").status_code == 200

        # TestClient runs background tasks before returning.
        assert _refreshed(stripe_mock) == set(ids)

    def test_balances_read_does_not_refresh_fresh_accounts(self, client, seed, stripe_mock):
        seed(balance_age=timedelta(minutes=5))

        assert client.get("/api/banking/balances").status_code == 200

        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_balances_read_still_serves_when_the_refresh_blows_up(
        self, client, seed, stripe_mock
    ):
        """A Stripe outage must degrade to stale numbers, not a failed page."""
        seed(balance_age=BALANCE_TTL * 2)
        stripe_mock.v1.financial_connections.accounts.refresh.side_effect = RuntimeError("boom")

        assert client.get("/api/banking/balances").status_code == 200


# ─── In-flight refreshes (billing storm guard) ─────────────────────


class TestInFlightRefreshes:
    """Asking costs money; the answer arrives later by webhook.

    Judging staleness on the answer alone means every page load re-bills while
    a refresh is in flight — and bills forever if the webhook never lands.
    """

    def test_repeated_reads_bill_once(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2)

        for _ in range(5):
            refresh_balances_if_stale(TEST_USER_ID)

        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 1

    def test_a_refresh_in_flight_is_not_requested_again(self, seed, stripe_mock):
        """The webhook has not landed, so the balance is still old — but we
        already asked, and asking again is what costs."""
        seed(balance_age=BALANCE_TTL * 2, requested_ago=timedelta(minutes=5))

        assert refresh_balances_if_stale(TEST_USER_ID) == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_a_stuck_account_backs_off_instead_of_billing_forever(self, seed, stripe_mock):
        """No webhook ever arrives. Without the stamp this account would be
        permanently stale and bill on every single dashboard load."""
        seed(balance_age=BALANCE_TTL * 100, requested_ago=timedelta(hours=1))

        for _ in range(10):
            refresh_balances_if_stale(TEST_USER_ID)

        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_it_retries_once_the_ttl_lapses(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2, requested_ago=BALANCE_TTL + timedelta(hours=1))

        assert refresh_balances_if_stale(TEST_USER_ID) == 1

    def test_a_failed_request_also_backs_off(self, seed, stripe_mock):
        """A Stripe error must not turn into a retry-per-page-load loop."""
        seed(balance_age=BALANCE_TTL * 2)
        stripe_mock.v1.financial_connections.accounts.refresh.side_effect = RuntimeError("boom")

        for _ in range(5):
            refresh_balances_if_stale(TEST_USER_ID)

        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 1

    def test_the_sweep_respects_it_too(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2, requested_ago=timedelta(minutes=5))

        assert refresh_all_stripe_balances() == 0

    def test_the_stamp_is_recorded(self, db, seed, stripe_mock):
        ids = seed(balance_age=BALANCE_TTL * 2)

        refresh_balances_if_stale(TEST_USER_ID)

        db.expire_all()
        assert db.get(Account, ids[0]).balance_refresh_requested_at is not None
