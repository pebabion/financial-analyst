"""Error-reporting configuration.

Sentry is a pipe to a third party from an application that handles bank data,
so the settings that keep data *out* of it are the ones worth locking. A future
version bump that flipped a default would otherwise be invisible until
something sensitive had already been sent.
"""

import pytest
import sentry_sdk

from app.core import sentry as sentry_module
from app.core.config import settings

_FAKE_DSN = "https://public@o0.ingest.sentry.io/1"


@pytest.fixture
def captured_init(monkeypatch) -> dict:
    """Record the kwargs passed to sentry_sdk.init without initialising it."""
    recorded: dict = {}

    def fake_init(**kwargs):
        recorded.update(kwargs)

    monkeypatch.setattr(sentry_sdk, "init", fake_init)
    return recorded


class TestDisabledByDefault:
    def test_no_dsn_means_no_initialisation(self, captured_init, monkeypatch):
        monkeypatch.setattr(settings, "SENTRY_DSN", "")

        assert sentry_module.configure_sentry() is False
        assert captured_init == {}

    def test_a_broken_sdk_does_not_stop_the_app_booting(self, monkeypatch):
        """An observability tool that can prevent startup is worse than none."""
        monkeypatch.setattr(settings, "SENTRY_DSN", _FAKE_DSN)

        def explode(**kwargs):
            raise RuntimeError("sentry is having a day")

        monkeypatch.setattr(sentry_sdk, "init", explode)

        assert sentry_module.configure_sentry() is False


class TestPrivacyDefaults:
    @pytest.fixture(autouse=True)
    def enabled(self, monkeypatch):
        monkeypatch.setattr(settings, "SENTRY_DSN", _FAKE_DSN)

    def test_it_initialises(self, captured_init):
        assert sentry_module.configure_sentry() is True
        assert captured_init["dsn"] == _FAKE_DSN

    def test_personally_identifying_data_is_off(self, captured_init):
        sentry_module.configure_sentry()
        assert captured_init["send_default_pii"] is False

    def test_request_bodies_are_never_sent(self, captured_init):
        """A Stripe webhook body is a complete financial event; a link-session
        request carries account handles. Neither should leave the process."""
        sentry_module.configure_sentry()
        assert captured_init["max_request_body_size"] == "never"

    def test_performance_tracing_is_off(self, captured_init):
        """Errors only — traces burn a separate free-tier quota."""
        sentry_module.configure_sentry()
        assert captured_init["traces_sample_rate"] == 0.0

    @pytest.mark.parametrize(
        "secret",
        [
            "x-internal-token",
            "stripe_secret_key",
            "stripe_webhook_secret",
            "clerk_secret_key",
            "chat_db_password",
            "anthropic_api_key",
            "access_token",
        ],
    )
    def test_our_own_secrets_are_scrubbed(self, captured_init, secret):
        """Sentry's defaults know about Authorization and cookies, but not
        about this application's secrets. Each has to be named."""
        sentry_module.configure_sentry()
        assert secret in captured_init["event_scrubber"].denylist

    def test_sentrys_own_defaults_are_kept_not_replaced(self, captured_init):
        """Extending the denylist must not drop what the SDK already covers.

        Compared case-insensitively: EventScrubber lowercases what it is given
        (which is also why the keys we add are written lowercase).
        """
        from sentry_sdk.scrubber import DEFAULT_DENYLIST

        sentry_module.configure_sentry()
        denylist = {entry.lower() for entry in captured_init["event_scrubber"].denylist}
        assert {entry.lower() for entry in DEFAULT_DENYLIST} <= denylist
