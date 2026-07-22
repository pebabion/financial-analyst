"""Unit tests for request-scoped Plaid client construction."""

import pytest

from app.core.config import settings
from app.core.plaid import PlaidConfigurationError, get_plaid_client


class _FakeApiClient:
    def __init__(self, configuration):
        self.configuration = configuration


class _FakePlaidApi:
    def __init__(self, api_client):
        self.api_client = api_client


def _capture_configuration(monkeypatch):
    monkeypatch.setattr("app.core.plaid.plaid.ApiClient", _FakeApiClient)
    monkeypatch.setattr("app.core.plaid.plaid_api.PlaidApi", _FakePlaidApi)


def test_sandbox_uses_sandbox_host_and_secret(monkeypatch):
    _capture_configuration(monkeypatch)
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "client-id")
    monkeypatch.setattr(settings, "PLAID_SANDBOX_SECRET", "sandbox-secret")

    client = get_plaid_client("sandbox")

    configuration = client.api_client.configuration
    assert configuration.host == "https://sandbox.plaid.com"
    assert configuration.api_key == {"clientId": "client-id", "secret": "sandbox-secret"}


def test_production_uses_production_host_and_secret(monkeypatch):
    _capture_configuration(monkeypatch)
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "client-id")
    monkeypatch.setattr(settings, "PLAID_PRODUCTION_SECRET", "production-secret")

    client = get_plaid_client("production")

    configuration = client.api_client.configuration
    assert configuration.host == "https://production.plaid.com"
    assert configuration.api_key == {"clientId": "client-id", "secret": "production-secret"}


@pytest.mark.parametrize(
    ("environment", "setting_name", "message"),
    [
        ("sandbox", "PLAID_CLIENT_ID", "PLAID_CLIENT_ID is not configured"),
        ("sandbox", "PLAID_SANDBOX_SECRET", "PLAID_SANDBOX_SECRET is not configured"),
        ("production", "PLAID_PRODUCTION_SECRET", "PLAID_PRODUCTION_SECRET is not configured"),
    ],
)
def test_missing_credentials_fail_closed(monkeypatch, environment, setting_name, message):
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "client-id")
    monkeypatch.setattr(settings, "PLAID_SANDBOX_SECRET", "sandbox-secret")
    monkeypatch.setattr(settings, "PLAID_PRODUCTION_SECRET", "production-secret")
    monkeypatch.setattr(settings, setting_name, "")

    with pytest.raises(PlaidConfigurationError, match=message):
        get_plaid_client(environment)


def test_unknown_environment_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "client-id")

    with pytest.raises(PlaidConfigurationError, match="Unsupported Plaid environment"):
        get_plaid_client("development")  # type: ignore[arg-type]
