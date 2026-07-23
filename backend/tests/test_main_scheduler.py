"""Units for the in-process daily-refresh scheduler and Stripe money parsing."""

from datetime import UTC, datetime, time

import stripe

from app.core.stripe_fc import usd_minor_units
from app.main import REFRESH_AT_UTC, seconds_until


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
