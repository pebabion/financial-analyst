"""The refresh tool: identity binding, honest statuses, and failure handling.

This is the only tool that spends money, so the tests care most about two
things: the model cannot choose whose data is refreshed, and the tool never
implies a refresh succeeded (or completed) when it did not.
"""

import json

import httpx
import pytest

from agent_graph.config import settings
from agent_graph.refresh_tool import build_refresh_tool
from tests.conftest import TEST_USER_ID

_OK = {
    "accounts": 2,
    "balances_requested": 2,
    "transactions_requested": 2,
    "retry_after_minutes": None,
    "provider_configured": True,
}


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", "test-secret")
    monkeypatch.setattr(settings, "BACKEND_INTERNAL_URL", "http://backend.test:8000")


@pytest.fixture
def captured(monkeypatch):
    """Record the outgoing request and control the reply."""
    calls: list[dict] = []
    reply: dict = {"json": _OK, "status": 200}

    def fake_post(url, *, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers or {}, "json": json or {}})
        if isinstance(reply.get("raise"), Exception):
            raise reply["raise"]
        request = httpx.Request("POST", url)
        return httpx.Response(
            reply["status"],
            json=reply["json"],
            request=request,
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    return calls, reply


def _run(tool) -> dict:
    return json.loads(tool.invoke({}))


class TestIdentityBinding:
    def test_the_tool_takes_no_arguments(self):
        """No knob for the model to turn: no user to target, and no way to
        force past the backend's TTL."""
        tool = build_refresh_tool(TEST_USER_ID)
        assert tool.args == {}

    def test_it_sends_the_identity_it_was_built_with(self, captured):
        calls, _ = captured
        _run(build_refresh_tool(TEST_USER_ID))
        assert calls[0]["json"] == {"user_id": TEST_USER_ID}

    def test_a_different_identity_produces_a_different_call(self, captured):
        calls, _ = captured
        _run(build_refresh_tool("user_someone_else"))
        assert calls[0]["json"] == {"user_id": "user_someone_else"}

    def test_it_presents_the_internal_token(self, captured):
        calls, _ = captured
        _run(build_refresh_tool(TEST_USER_ID))
        assert calls[0]["headers"]["X-Internal-Token"] == "test-secret"

    def test_it_calls_the_internal_route_on_the_backend(self, captured):
        calls, _ = captured
        _run(build_refresh_tool(TEST_USER_ID))
        assert calls[0]["url"] == "http://backend.test:8000/internal/refresh"

    def test_a_trailing_slash_on_the_base_url_does_not_double_up(self, captured, monkeypatch):
        monkeypatch.setattr(settings, "BACKEND_INTERNAL_URL", "http://backend.test:8000/")
        calls, _ = captured
        _run(build_refresh_tool(TEST_USER_ID))
        assert calls[0]["url"] == "http://backend.test:8000/internal/refresh"


class TestStatuses:
    def test_requested(self, captured):
        _, reply = captured
        reply["json"] = _OK
        result = _run(build_refresh_tool(TEST_USER_ID))
        assert result["status"] == "requested"
        assert result["balances_requested"] == 2

    def test_already_fresh_carries_the_wait(self, captured):
        _, reply = captured
        reply["json"] = {
            "accounts": 1,
            "balances_requested": 0,
            "transactions_requested": 0,
            "retry_after_minutes": 90,
            "provider_configured": True,
        }
        result = _run(build_refresh_tool(TEST_USER_ID))
        assert result["status"] == "already_fresh"
        assert result["retry_after_minutes"] == 90

    def test_nothing_due_without_a_wait_is_not_called_already_fresh(self, captured):
        """Accounts exist and nothing was asked, but no wait was reported — the
        reason is ineligibility, not freshness. Saying "refreshed recently" here
        would be a statement the backend never made."""
        _, reply = captured
        reply["json"] = {
            "accounts": 1,
            "balances_requested": 0,
            "transactions_requested": 0,
            "retry_after_minutes": None,
            "provider_configured": True,
        }
        assert _run(build_refresh_tool(TEST_USER_ID))["status"] == "nothing_due"

    def test_no_accounts_is_distinct_from_already_fresh(self, captured):
        _, reply = captured
        reply["json"] = {
            "accounts": 0,
            "balances_requested": 0,
            "transactions_requested": 0,
            "retry_after_minutes": None,
            "provider_configured": True,
        }
        assert _run(build_refresh_tool(TEST_USER_ID))["status"] == "no_accounts"

    def test_unconfigured_provider_is_unavailable_not_fresh(self, captured):
        _, reply = captured
        reply["json"] = {
            "accounts": 1,
            "balances_requested": 0,
            "transactions_requested": 0,
            "retry_after_minutes": None,
            "provider_configured": False,
        }
        assert _run(build_refresh_tool(TEST_USER_ID))["status"] == "unavailable"


class TestFailures:
    def test_no_token_configured_short_circuits_without_calling(self, captured, monkeypatch):
        monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", "")
        calls, _ = captured

        result = _run(build_refresh_tool(TEST_USER_ID))

        assert result["status"] == "unavailable"
        assert calls == []

    def test_a_timeout_is_reported_as_unknown_not_failed(self, captured):
        """The backend may already have asked the provider, so claiming failure would
        be wrong and inviting a retry would be worse."""
        _, reply = captured
        reply["raise"] = httpx.TimeoutException("too slow")

        result = _run(build_refresh_tool(TEST_USER_ID))

        assert result["status"] == "unknown"
        assert "not retry" in result["error"]

    def test_an_http_error_is_unavailable(self, captured):
        _, reply = captured
        reply["status"] = 503
        reply["json"] = {"detail": "internal_api_disabled"}

        result = _run(build_refresh_tool(TEST_USER_ID))

        assert result["status"] == "unavailable"
        assert "503" in result["error"]

    def test_an_unreachable_backend_is_unavailable(self, captured):
        _, reply = captured
        reply["raise"] = httpx.ConnectError("no route")
        assert _run(build_refresh_tool(TEST_USER_ID))["status"] == "unavailable"

    def test_a_nonsense_reply_does_not_become_a_success(self, captured):
        _, reply = captured
        reply["json"] = ["not", "a", "dict"]
        assert _run(build_refresh_tool(TEST_USER_ID))["status"] == "unavailable"

    def test_it_never_raises_into_the_agent_loop(self, captured):
        """A tool exception would surface as a broken turn; every failure has to
        come back as a readable JSON status instead."""
        _, reply = captured
        reply["raise"] = httpx.ConnectError("no route")
        assert isinstance(_run(build_refresh_tool(TEST_USER_ID)), dict)
