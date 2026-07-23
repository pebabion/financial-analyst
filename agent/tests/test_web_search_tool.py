"""Tests for the Linkup-backed public web-search tool."""

import json

import httpx

from agent_graph.web_search_tool import build_web_search_tool


def _response(status_code: int, payload: object) -> httpx.Response:
    request = httpx.Request("POST", "https://api.linkup.so/v1/search")
    return httpx.Response(status_code, json=payload, request=request)


def test_search_web_sends_linkup_request(monkeypatch):
    captured: dict = {}

    def fake_post(url, **kwargs):
        captured.update({"url": url, **kwargs})
        return _response(
            200,
            {
                "results": [
                    {
                        "name": "Federal Reserve",
                        "url": "https://www.federalreserve.gov/example",
                        "content": "Example result",
                        "type": "text",
                    }
                ]
            },
        )

    monkeypatch.setattr("agent_graph.web_search_tool.httpx.post", fake_post)
    search_web = build_web_search_tool("linkup-test-key")

    result = json.loads(
        search_web.invoke(
            {
                "query": "latest Federal Reserve rate decision",
                "depth": "standard",
                "max_results": 3,
                "include_domains": ["federalreserve.gov"],
                "from_date": "2026-07-01",
            }
        )
    )

    assert result["results"][0]["name"] == "Federal Reserve"
    assert captured["url"] == "https://api.linkup.so/v1/search"
    assert captured["headers"]["Authorization"] == "Bearer linkup-test-key"
    assert captured["json"] == {
        "q": "latest Federal Reserve rate decision",
        "depth": "standard",
        "outputType": "searchResults",
        "maxResults": 3,
        "includeDomains": ["federalreserve.gov"],
        "fromDate": "2026-07-01",
    }


def test_search_web_reports_missing_configuration():
    result = json.loads(build_web_search_tool("").invoke({"query": "current inflation rate"}))
    assert "LINKUP_API_KEY" in result["error"]


def test_search_web_rejects_invalid_input():
    search_web = build_web_search_tool("linkup-test-key")
    assert "must not be empty" in json.loads(search_web.invoke({"query": "  "}))["error"]
    assert (
        "between 1 and 10"
        in json.loads(search_web.invoke({"query": "inflation", "max_results": 11}))["error"]
    )


def test_search_web_handles_linkup_http_error(monkeypatch):
    monkeypatch.setattr(
        "agent_graph.web_search_tool.httpx.post",
        lambda *args, **kwargs: _response(401, {"detail": "unauthorized"}),
    )
    result = json.loads(build_web_search_tool("bad-key").invoke({"query": "inflation"}))
    assert result == {"error": "Linkup search failed with HTTP 401."}


def test_search_web_handles_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr("agent_graph.web_search_tool.httpx.post", timeout)
    result = json.loads(build_web_search_tool("linkup-test-key").invoke({"query": "inflation"}))
    assert "timed out" in result["error"]


def test_search_web_rejects_unexpected_response(monkeypatch):
    monkeypatch.setattr(
        "agent_graph.web_search_tool.httpx.post",
        lambda *args, **kwargs: _response(200, {"answer": "missing results"}),
    )
    result = json.loads(build_web_search_tool("linkup-test-key").invoke({"query": "inflation"}))
    assert "unexpected response shape" in result["error"]


def test_search_web_frames_and_caps_untrusted_content(monkeypatch):
    """Page content is untrusted (prompt-injection vector): it must be relabeled
    `untrusted_content`, capped, and accompanied by an explicit note."""
    long_content = "x" * 20_000

    def fake_post(url, **kwargs):
        return _response(
            200,
            {
                "results": [
                    {"name": "Src", "url": "https://e.com", "content": long_content, "type": "text"}
                ]
            },
        )

    monkeypatch.setattr("agent_graph.web_search_tool.httpx.post", fake_post)
    result = json.loads(build_web_search_tool("linkup-test-key").invoke({"query": "inflation"}))
    entry = result["results"][0]
    assert entry["name"] == "Src"
    assert "content" not in entry  # relabeled, not left under the trusted-looking key
    assert entry["untrusted_content"].endswith("…[truncated]")
    assert len(entry["untrusted_content"]) < 20_000
    assert "untrusted" in result["_note"].lower()
