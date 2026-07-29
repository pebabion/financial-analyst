"""Transaction subscriptions: the recurring Stripe charge, turned off and on.

Stripe bills the transactions feature per institution per month for as long as
an account stays subscribed, and nothing in the product ever unsubscribed.
These tests pin the two properties that matter: we stop paying for users who
stopped paying us, and we never destroy anything doing it.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

import app.services.stripe_subscriptions as subs_module
from app.core.config import settings
from app.models.banking import Account, Enrollment, ProviderAccount
from app.services.stripe_subscriptions import (
    DORMANT_AFTER,
    reconcile_plan,
    reconcile_subscription_states,
    resubscribe_transactions,
    unsubscribe_dormant_users,
    unsubscribe_transactions,
)
from tests.conftest import TEST_USER_ID


@pytest.fixture(autouse=True)
def stripe_configured(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_x")


@pytest.fixture
def stripe_mock(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(subs_module, "stripe_client", lambda: client)
    return client


def _ids(mock_call) -> set[str]:
    return {call.args[0] for call in mock_call.call_args_list}


@pytest.fixture
def enroll(db, user_factory):
    counter = {"n": 0}

    def _make(
        user_id=TEST_USER_ID,
        *,
        subscribed=True,
        disconnected=False,
        accounts=1,
        last_active_ago=timedelta(minutes=5),
        plan="pro",
    ) -> Enrollment:
        now = datetime.now(UTC)
        user = user_factory(user_id, email=f"{user_id}@t.com")
        user.plan = plan
        user.last_active_at = None if last_active_ago is None else now - last_active_ago

        counter["n"] += 1
        enrollment = Enrollment(
            id=f"fcsess_{counter['n']}",
            user_id=user_id,
            institution_id="inst",
            institution_name="Bank",
            transactions_subscribed=subscribed,
            disconnected_at=now if disconnected else None,
        )
        db.add(enrollment)
        db.flush()
        for i in range(accounts):
            provider_id = f"fca_{counter['n']}_{i}"
            account_id = f"acc_{counter['n']}_{i}"
            db.add(
                Account(
                    id=account_id,
                    enrollment_id=enrollment.id,
                    institution_id="inst",
                    institution_name="Bank",
                    name="Acct",
                    type="cash",
                    subtype="checking",
                    currency="USD",
                    last_four=f"{i:04d}",
                    status="active",
                    synced_at=now,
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
        db.commit()
        return enrollment

    return _make


# ─── Unsubscribe ───────────────────────────────────────────────────


class TestUnsubscribe:
    def test_unsubscribes_every_account_and_records_it(self, db, enroll, stripe_mock):
        enrollment = enroll(accounts=2)

        assert unsubscribe_transactions(db, TEST_USER_ID) == 1

        unsub = stripe_mock.v1.financial_connections.accounts.unsubscribe
        assert _ids(unsub) == {"fca_1_0", "fca_1_1"}
        assert all(
            c.kwargs["params"] == {"features": ["transactions"]} for c in unsub.call_args_list
        )
        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is False

    def test_never_disconnects_or_deletes(self, db, enroll, stripe_mock):
        """Unsubscribing must stay reversible — the data and the link survive."""
        enrollment = enroll()

        unsubscribe_transactions(db, TEST_USER_ID)

        stripe_mock.v1.financial_connections.accounts.disconnect.assert_not_called()
        db.refresh(enrollment)
        assert enrollment.disconnected_at is None
        assert db.query(Account).count() == 1

    def test_is_idempotent(self, db, enroll, stripe_mock):
        """A user downgraded last month must not be re-unsubscribed daily."""
        enroll()
        assert unsubscribe_transactions(db, TEST_USER_ID) == 1
        assert unsubscribe_transactions(db, TEST_USER_ID) == 0
        assert stripe_mock.v1.financial_connections.accounts.unsubscribe.call_count == 1

    def test_skips_disconnected_enrollments(self, db, enroll, stripe_mock):
        enroll(disconnected=True)
        assert unsubscribe_transactions(db, TEST_USER_ID) == 0
        stripe_mock.v1.financial_connections.accounts.unsubscribe.assert_not_called()

    def test_never_touches_another_users_accounts(self, db, enroll, stripe_mock):
        enroll(TEST_USER_ID)
        other = enroll("user_other")

        unsubscribe_transactions(db, TEST_USER_ID)

        assert _ids(stripe_mock.v1.financial_connections.accounts.unsubscribe) == {"fca_1_0"}
        db.refresh(other)
        assert other.transactions_subscribed is True

    def test_partial_failure_leaves_the_flag_set_for_retry(self, db, enroll, stripe_mock):
        """Flipping the flag on a half-done enrollment would strand the
        remaining account subscribed — and billing — with nothing to retry it."""
        enrollment = enroll(accounts=2)
        stripe_mock.v1.financial_connections.accounts.unsubscribe.side_effect = [
            RuntimeError("boom"),
            None,
        ]

        assert unsubscribe_transactions(db, TEST_USER_ID) == 0

        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is True

    def test_noop_when_stripe_unconfigured(self, db, enroll, stripe_mock, monkeypatch):
        enroll()
        monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
        assert unsubscribe_transactions(db, TEST_USER_ID) == 0
        stripe_mock.v1.financial_connections.accounts.unsubscribe.assert_not_called()


# ─── Resubscribe ───────────────────────────────────────────────────


class TestResubscribe:
    def test_resubscribes_an_unsubscribed_user(self, db, enroll, stripe_mock):
        enrollment = enroll(subscribed=False)

        assert resubscribe_transactions(db, TEST_USER_ID) == 1

        assert _ids(stripe_mock.v1.financial_connections.accounts.subscribe) == {"fca_1_0"}
        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is True

    def test_skips_users_already_subscribed(self, db, enroll, stripe_mock):
        enroll(subscribed=True)
        assert resubscribe_transactions(db, TEST_USER_ID) == 0
        stripe_mock.v1.financial_connections.accounts.subscribe.assert_not_called()

    def test_upgrade_after_downgrade_round_trips(self, db, enroll, stripe_mock):
        enrollment = enroll()

        unsubscribe_transactions(db, TEST_USER_ID)
        resubscribe_transactions(db, TEST_USER_ID)

        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is True
        assert enrollment.disconnected_at is None


# ─── Plan reconciliation ───────────────────────────────────────────


class TestReconcilePlan:
    def test_downgrade_unsubscribes(self, db, enroll, stripe_mock):
        enroll()
        reconcile_plan(db, TEST_USER_ID, is_pro=False)
        stripe_mock.v1.financial_connections.accounts.unsubscribe.assert_called_once()

    def test_upgrade_resubscribes(self, db, enroll, stripe_mock):
        enroll(subscribed=False)
        reconcile_plan(db, TEST_USER_ID, is_pro=True)
        stripe_mock.v1.financial_connections.accounts.subscribe.assert_called_once()


# ─── Durable reconciliation ────────────────────────────────────────


class TestReconcileSubscriptionStates:
    def test_unsubscribes_an_active_free_user(self, db, enroll, stripe_mock):
        enrollment = enroll(plan="free", subscribed=True)

        assert reconcile_subscription_states(db) == 1

        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is False

    def test_resubscribes_an_active_pro_user(self, db, enroll, stripe_mock):
        enrollment = enroll(plan="pro", subscribed=False)

        assert reconcile_subscription_states(db) == 1

        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is True

    def test_retries_a_failed_unsubscribe_on_the_next_pass(self, db, enroll, stripe_mock):
        enrollment = enroll(plan="free", subscribed=True)
        unsubscribe = stripe_mock.v1.financial_connections.accounts.unsubscribe
        unsubscribe.side_effect = RuntimeError("temporary")

        assert reconcile_subscription_states(db) == 0
        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is True

        unsubscribe.side_effect = None
        assert reconcile_subscription_states(db) == 1
        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is False

    def test_retries_a_failed_resubscribe_on_the_next_pass(self, db, enroll, stripe_mock):
        enrollment = enroll(plan="pro", subscribed=False)
        subscribe = stripe_mock.v1.financial_connections.accounts.subscribe
        subscribe.side_effect = RuntimeError("temporary")

        assert reconcile_subscription_states(db) == 0
        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is False

        subscribe.side_effect = None
        assert reconcile_subscription_states(db) == 1
        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is True

    def test_dormant_pro_user_stays_unsubscribed(self, db, enroll, stripe_mock):
        enroll(
            plan="pro",
            subscribed=False,
            last_active_ago=DORMANT_AFTER + timedelta(days=1),
        )

        assert reconcile_subscription_states(db) == 0
        stripe_mock.v1.financial_connections.accounts.subscribe.assert_not_called()


# ─── Dormancy sweep ────────────────────────────────────────────────


class TestDormancySweep:
    def test_unsubscribes_a_dormant_user(self, db, enroll, stripe_mock):
        enrollment = enroll(last_active_ago=DORMANT_AFTER + timedelta(days=1))

        assert unsubscribe_dormant_users(db) == 1

        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is False

    def test_unsubscribes_dormant_pro_users_too(self, db, enroll, stripe_mock):
        """Still paying but gone for a month: either churning or dormant, and
        either way we can switch the feed back on the moment they return."""
        enroll(plan="pro", last_active_ago=DORMANT_AFTER * 2)
        assert unsubscribe_dormant_users(db) == 1

    def test_unsubscribes_users_never_seen(self, db, enroll, stripe_mock):
        enroll(last_active_ago=None)
        assert unsubscribe_dormant_users(db) == 1

    def test_leaves_recently_active_users_alone(self, db, enroll, stripe_mock):
        enroll(last_active_ago=timedelta(days=1))
        assert unsubscribe_dormant_users(db) == 0
        stripe_mock.v1.financial_connections.accounts.unsubscribe.assert_not_called()

    def test_ignores_already_unsubscribed_enrollments(self, db, enroll, stripe_mock):
        enroll(subscribed=False, last_active_ago=DORMANT_AFTER * 2)
        assert unsubscribe_dormant_users(db) == 0
        stripe_mock.v1.financial_connections.accounts.unsubscribe.assert_not_called()

    def test_sweeps_only_the_dormant_in_a_mixed_population(self, db, enroll, stripe_mock):
        active = enroll("user_active", last_active_ago=timedelta(hours=1))
        dormant = enroll("user_dormant", last_active_ago=DORMANT_AFTER * 2)

        assert unsubscribe_dormant_users(db) == 1

        db.refresh(active)
        db.refresh(dormant)
        assert active.transactions_subscribed is True
        assert dormant.transactions_subscribed is False

    def test_noop_when_stripe_unconfigured(self, db, enroll, stripe_mock, monkeypatch):
        enroll(last_active_ago=DORMANT_AFTER * 2)
        monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
        assert unsubscribe_dormant_users(db) == 0
