"""Tests for the optional LangSmith tracing config bridge."""

import os

from app.core.config import Settings, _configure_langsmith

_LS_KEYS = ("LANGSMITH_TRACING", "LANGSMITH_ENDPOINT", "LANGSMITH_API_KEY", "LANGSMITH_PROJECT")


def _isolated_env(monkeypatch):
    """Give the test a private copy of os.environ so mutations don't leak."""
    monkeypatch.setattr(os, "environ", dict(os.environ))
    for key in _LS_KEYS:
        os.environ.pop(key, None)


def test_not_exported_when_tracing_disabled(monkeypatch):
    _isolated_env(monkeypatch)
    _configure_langsmith(Settings(LANGSMITH_TRACING=False, LANGSMITH_API_KEY="lsv2_x"))
    assert "LANGSMITH_TRACING" not in os.environ


def test_not_exported_without_api_key(monkeypatch):
    _isolated_env(monkeypatch)
    _configure_langsmith(Settings(LANGSMITH_TRACING=True, LANGSMITH_API_KEY=""))
    assert "LANGSMITH_TRACING" not in os.environ


def test_exported_when_enabled(monkeypatch):
    _isolated_env(monkeypatch)
    _configure_langsmith(
        Settings(
            LANGSMITH_TRACING=True,
            LANGSMITH_API_KEY="lsv2_secret",
            LANGSMITH_PROJECT="proj-x",
            LANGSMITH_ENDPOINT="https://api.smith.langchain.com",
        )
    )
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "lsv2_secret"
    assert os.environ["LANGSMITH_PROJECT"] == "proj-x"
    assert os.environ["LANGSMITH_ENDPOINT"] == "https://api.smith.langchain.com"
