"""Units for the separate maintenance worker and Stripe money parsing."""

from datetime import UTC, datetime, time
from unittest.mock import patch

import stripe

from app.core.stripe_fc import usd_minor_units
from app.maintenance_worker import MAINTENANCE_AT_UTC, run_cost_maintenance, seconds_until


class TestSecondsUntil:
    def test_later_today(self):
        now = datetime(2026, 7, 23, 10, 0, tzinfo=UTC)
        assert seconds_until(time(hour=12, minute=30), now) == 2.5 * 3600

    def test_wraps_to_tomorrow_when_already_past(self):
        now = datetime(2026, 7, 23, 13, 0, tzinfo=UTC)
        assert seconds_until(time(hour=12, minute=30), now) == 23.5 * 3600

    def test_exact_boundary_schedules_tomorrow(self):
        now = datetime(2026, 7, 23, 12, 30, tzinfo=UTC)
        assert seconds_until(time(hour=12, minute=30), now) == 24 * 3600

    def test_configured_refresh_time(self):
        assert time(hour=12, minute=30) == MAINTENANCE_AT_UTC


class TestCostMaintenanceWorker:
    """Both daily sweeps bound Stripe spend, so neither may be skipped."""

    @patch("app.maintenance_worker.reconcile_subscription_states")
    @patch("app.maintenance_worker.refresh_due_balances")
    def test_runs_both_jobs(self, refresh, reconcile):
        run_cost_maintenance()
        refresh.assert_called_once()
        reconcile.assert_called_once()

    @patch("app.maintenance_worker.reconcile_subscription_states")
    @patch("app.maintenance_worker.refresh_due_balances")
    def test_reconciliation_still_runs_when_refresh_blows_up(self, refresh, reconcile):
        refresh.side_effect = RuntimeError("stripe down")

        run_cost_maintenance()

        reconcile.assert_called_once()

    @patch("app.maintenance_worker.reconcile_subscription_states")
    @patch("app.maintenance_worker.refresh_due_balances")
    def test_failing_jobs_never_kill_the_worker(self, refresh, reconcile):
        refresh.side_effect = RuntimeError("boom")
        reconcile.side_effect = RuntimeError("boom")

        run_cost_maintenance()  # must not raise


class TestUsdMinorUnits:
    def test_none(self):
        assert usd_minor_units(None) is None

    def test_plain_dict(self):
        assert usd_minor_units({"usd": 123456}) == 123456
        assert usd_minor_units({"eur": 5}) is None

    def test_real_stripe_object(self):
        currency_map = stripe.StripeObject.construct_from({"usd": 200000}, "sk_test")
        assert usd_minor_units(currency_map) == 200000

    def test_object_without_usd(self):
        empty = stripe.StripeObject.construct_from({}, "sk_test")
        assert usd_minor_units(empty) is None
