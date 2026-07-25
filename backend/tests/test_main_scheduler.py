"""Units for the in-process daily-refresh scheduler and Stripe money parsing."""

from datetime import UTC, datetime, time
from unittest.mock import patch

import stripe

from app.core.stripe_fc import usd_minor_units
from app.main import REFRESH_AT_UTC, _daily_cost_maintenance, seconds_until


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
        assert time(hour=12, minute=30) == REFRESH_AT_UTC


class TestDailyCostMaintenance:
    """Both daily sweeps bound Stripe spend, so neither may be skipped."""

    @patch("app.services.stripe_subscriptions.unsubscribe_dormant_users")
    @patch("app.services.stripe_refresh.refresh_all_stripe_balances")
    def test_runs_both_sweeps(self, refresh, unsubscribe):
        _daily_cost_maintenance()
        refresh.assert_called_once()
        unsubscribe.assert_called_once()

    @patch("app.services.stripe_subscriptions.unsubscribe_dormant_users")
    @patch("app.services.stripe_refresh.refresh_all_stripe_balances")
    def test_unsubscribe_still_runs_when_the_refresh_blows_up(self, refresh, unsubscribe):
        """The refresh merely wastes money if it fails; the unsubscribe sweep
        is what *stops* money, so it must not be collateral damage."""
        refresh.side_effect = RuntimeError("stripe down")

        _daily_cost_maintenance()

        unsubscribe.assert_called_once()

    @patch("app.services.stripe_subscriptions.unsubscribe_dormant_users")
    @patch("app.services.stripe_refresh.refresh_all_stripe_balances")
    def test_a_failing_sweep_never_kills_the_scheduler(self, refresh, unsubscribe):
        refresh.side_effect = RuntimeError("boom")
        unsubscribe.side_effect = RuntimeError("boom")

        _daily_cost_maintenance()  # must not raise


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
