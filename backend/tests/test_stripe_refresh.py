"""Background balance-refresh scoping and billing-storm guards."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import MagicMock

import pytest

import app.services.stripe_refresh as refresh_module
from app.core.config import settings
from app.models.banking import Account, Balance, Enrollment, ProviderAccount
from app.services.stripe_refresh import ACTIVE_WITHIN, BALANCE_TTL, refresh_due_balances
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
        enrollment_id = f"fcsess_{counter['n']}"
        db.add(
            Enrollment(
                id=enrollment_id,
                user_id=user_id,
                institution_id="inst",
                institution_name="Bank",
                disconnected_at=now if disconnected else None,
            )
        )
        db.flush()

        ids = []
        for i in range(accounts):
            provider_id = f"fca_{counter['n']}_{i}"
            account_id = f"acc_{counter['n']}_{i}"
            ids.append(provider_id)
            db.add(
                Account(
                    id=account_id,
                    enrollment_id=enrollment_id,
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
            db.flush()
            db.add(
                ProviderAccount(
                    id=provider_id,
                    account_id=account_id,
                    status="active",
                    is_current=True,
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


class TestWorkerScope:
    def test_refreshes_active_pro_user_with_stale_balance(self, seed, stripe_mock):
        ids = seed(balance_age=BALANCE_TTL + timedelta(hours=1))
        assert refresh_due_balances() == 1
        assert _refreshed(stripe_mock) == set(ids)

    def test_refreshes_account_that_has_no_balance_row_yet(self, seed, stripe_mock):
        ids = seed(balance_age=None)
        assert refresh_due_balances() == 1
        assert _refreshed(stripe_mock) == set(ids)

    def test_skips_fresh_balances(self, seed, stripe_mock):
        seed(balance_age=timedelta(hours=1))
        assert refresh_due_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    @pytest.mark.parametrize("plan", ["free", None])
    def test_skips_users_without_a_synced_pro_plan(self, seed, stripe_mock, plan):
        seed(plan=plan, balance_age=BALANCE_TTL * 10)
        assert refresh_due_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    @pytest.mark.parametrize(
        "last_active_ago",
        [ACTIVE_WITHIN + timedelta(days=1), None],
        ids=["dormant", "never-seen"],
    )
    def test_skips_inactive_users(self, seed, stripe_mock, last_active_ago):
        seed(last_active_ago=last_active_ago, balance_age=BALANCE_TTL * 10)
        assert refresh_due_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_skips_disconnected_enrollments(self, seed, stripe_mock):
        seed(disconnected=True, balance_age=BALANCE_TTL * 10)
        assert refresh_due_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_refreshes_only_eligible_accounts_in_a_mixed_population(self, seed, stripe_mock):
        stale = BALANCE_TTL * 10
        eligible = seed("user_pro_active", balance_age=stale)
        seed("user_free", plan="free", balance_age=stale)
        seed("user_dormant", last_active_ago=ACTIVE_WITHIN * 2, balance_age=stale)
        seed("user_fresh", balance_age=timedelta(minutes=1))

        assert refresh_due_balances() == 1
        assert _refreshed(stripe_mock) == set(eligible)

    def test_one_provider_failure_does_not_stop_the_rest(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2, accounts=2)
        stripe_mock.v1.financial_connections.accounts.refresh.side_effect = [
            RuntimeError("boom"),
            None,
        ]
        assert refresh_due_balances() == 1
        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 2

    def test_noop_when_stripe_unconfigured(self, seed, stripe_mock, monkeypatch):
        seed(balance_age=BALANCE_TTL * 2)
        monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
        assert refresh_due_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()


class TestDashboardReads:
    def test_balances_read_never_calls_stripe(self, client, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2)

        response = client.get("/api/banking/balances")

        assert response.status_code == 200
        assert response.json()[0]["updated_at"] is not None
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()


class TestAtomicClaims:
    def test_repeated_worker_passes_bill_once(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2)

        for _ in range(5):
            refresh_due_balances()

        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 1

    def test_two_workers_that_select_together_still_bill_once(self, seed, stripe_mock, monkeypatch):
        """Both workers see the candidate; the UPDATE RETURNING claim picks one."""
        seed(balance_age=BALANCE_TTL * 2)
        original = refresh_module._due_accounts
        selected = Barrier(2)

        def select_together(db, **kwargs):
            ids = original(db, **kwargs)
            selected.wait(timeout=5)
            return ids

        monkeypatch.setattr(refresh_module, "_due_accounts", select_together)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: refresh_due_balances(), range(2)))

        assert sum(results) == 1
        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 1

    def test_in_flight_refresh_is_not_requested_again(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2, requested_ago=timedelta(minutes=5))
        assert refresh_due_balances() == 0
        stripe_mock.v1.financial_connections.accounts.refresh.assert_not_called()

    def test_it_retries_once_the_ttl_lapses(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2, requested_ago=BALANCE_TTL + timedelta(hours=1))
        assert refresh_due_balances() == 1

    def test_failed_request_also_backs_off(self, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2)
        stripe_mock.v1.financial_connections.accounts.refresh.side_effect = RuntimeError("boom")

        for _ in range(5):
            refresh_due_balances()

        assert stripe_mock.v1.financial_connections.accounts.refresh.call_count == 1

    def test_the_claim_is_persisted_before_the_provider_call(self, db, seed, stripe_mock):
        seed(balance_age=BALANCE_TTL * 2)
        logical_account_id = db.query(Account.id).scalar()

        def assert_claim_then_fail(*args, **kwargs):
            with TestSession() as independent:
                assert (
                    independent.get(Account, logical_account_id).balance_refresh_requested_at
                    is not None
                )
            raise RuntimeError("provider failed")

        stripe_mock.v1.financial_connections.accounts.refresh.side_effect = assert_claim_then_fail
        refresh_due_balances()

        db.expire_all()
        assert db.get(Account, logical_account_id).balance_refresh_requested_at is not None
