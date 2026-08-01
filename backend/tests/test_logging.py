"""Log output shape.

Worth locking rather than eyeballing: the whole value of structured logs is
that something downstream parses them, so a silently changed field name or a
line that stops being valid JSON is a real regression — and one you would only
notice next time you were debugging under pressure.
"""

import json
import logging

import pytest

from app.core.logging import JsonFormatter, configure_logging


def _emit(record_factory) -> dict:
    """Format one record with JsonFormatter and return the parsed payload."""
    return json.loads(JsonFormatter().format(record_factory()))


def _record(**kwargs) -> logging.LogRecord:
    defaults = {
        "name": "app.services.stripe_refresh",
        "level": logging.INFO,
        "pathname": "stripe_refresh.py",
        "lineno": 42,
        "msg": "requested %d refresh(es)",
        "args": (3,),
        "exc_info": None,
    }
    defaults.update(kwargs)
    return logging.LogRecord(**defaults)


class TestJsonFormatter:
    def test_emits_one_parseable_object_per_line(self):
        payload = _emit(_record)
        assert payload["event"] == "requested 3 refresh(es)"
        assert payload["level"] == "info"
        assert payload["logger"] == "app.services.stripe_refresh"

    def test_carries_a_timestamp(self):
        """The bug that motivated this module: app lines had no time at all."""
        payload = _emit(_record)
        assert payload["timestamp"].endswith("+00:00")

    def test_field_names_match_the_agent_service(self):
        """Both services feed one aggregator. The agent logs through structlog
        as timestamp/level/logger/event; diverging here would mean maintaining
        two parsers for one stack."""
        assert set(_emit(_record)) == {"timestamp", "level", "logger", "event"}

    def test_extras_become_their_own_fields(self):
        """`extra=` is what makes a line queryable — user_id as a field beats
        the same value interpolated into prose."""
        payload = _emit(lambda: _record(msg="refresh requested", args=()))
        assert "user_id" not in payload

        record = _record(msg="refresh requested", args=())
        record.user_id = "user_abc"
        record.accounts = 2
        payload = json.loads(JsonFormatter().format(record))
        assert payload["user_id"] == "user_abc"
        assert payload["accounts"] == 2

    def test_exceptions_are_included_as_text(self):
        try:
            raise ValueError("stripe exploded")
        except ValueError:
            import sys

            payload = _emit(lambda: _record(exc_info=sys.exc_info()))
        assert "ValueError: stripe exploded" in payload["exception"]

    def test_an_unserializable_extra_does_not_lose_the_line(self):
        """A logging call must never raise into the code it is observing."""
        record = _record(msg="odd", args=())
        record.weird = object()
        payload = json.loads(JsonFormatter().format(record))
        assert payload["event"] == "odd"
        assert "object object" in payload["weird"]


class TestConfigureLogging:
    @pytest.fixture(autouse=True)
    def restore_root(self):
        root = logging.getLogger()
        saved = (root.handlers[:], root.level)
        yield
        root.handlers, root.level = saved

    @pytest.mark.parametrize(
        ("log_format", "expected"), [("json", JsonFormatter), ("text", logging.Formatter)]
    )
    def test_installs_the_requested_formatter(self, log_format, expected):
        configure_logging(log_format)
        formatter = logging.getLogger().handlers[0].formatter
        assert type(formatter) is expected

    def test_text_output_is_timestamped_too(self):
        """Local development should not lose the thing prod just gained."""
        configure_logging("text")
        formatter = logging.getLogger().handlers[0].formatter
        assert "asctime" in formatter._fmt

    def test_uvicorn_logs_are_routed_through_our_handler(self):
        """Uvicorn installs its own handlers on import; left alone, request
        lines bypass this config and stay unstructured."""
        access = logging.getLogger("uvicorn.access")
        access.handlers = [logging.StreamHandler()]

        configure_logging("json")

        assert access.handlers == []
        assert access.propagate is True

    def test_it_replaces_rather_than_appends_handlers(self):
        """Called twice (import order, tests, reload) it must not double-log."""
        configure_logging("json")
        configure_logging("json")
        assert len(logging.getLogger().handlers) == 1
