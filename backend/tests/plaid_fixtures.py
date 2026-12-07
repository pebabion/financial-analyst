"""Plaid test doubles shared by the Plaid test modules.

Fixtures here are re-exported from conftest, so tests take them as
parameters without importing them.
"""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from plaid import ApiException

import app.services.plaid_link as plaid_link
import app.services.plaid_sync as plaid_sync
from app.core.config import settings

KEY = Fernet.generate_key().decode()
LINK_TOKEN = "link-sandbox-abc"
ACCESS_TOKEN = "access-sandbox-secret"


@pytest.fixture
def plaid_settings(monkeypatch):
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "client_123")
    monkeypatch.setattr(settings, "PLAID_ENV", "sandbox")
    monkeypatch.setattr(settings, "PLAID_SANDBOX_SECRET", "sandbox_secret")
    monkeypatch.setattr(settings, "PLAID_PRODUCTION_SECRET", "")
    monkeypatch.setattr(settings, "PLAID_TOKEN_ENCRYPTION_KEYS", KEY)
    monkeypatch.setattr(settings, "PLAID_WEBHOOK_URL", "")
    monkeypatch.setattr(settings, "PLAID_REDIRECT_URI", "")


def _api_error(code: str, status: int = 400) -> ApiException:
    exc = ApiException(status=status, reason="Bad Request")
    exc.body = json.dumps({"error_code": code, "error_message": "nope"})
    return exc


def _plaid_account(
    account_id="acct_checking",
    name="Plaid Checking",
    type_="depository",
    subtype="checking",
    mask="0000",
    available=100.1,
    current=110.2,
    last_updated=None,
):
    return SimpleNamespace(
        account_id=account_id,
        name=name,
        official_name=None,
        type=type_,
        subtype=subtype,
        mask=mask,
        balances=SimpleNamespace(
            available=available,
            current=current,
            iso_currency_code="USD",
            last_updated_datetime=last_updated,
        ),
    )


@pytest.fixture
def plaid_mock(monkeypatch, plaid_settings):
    client = MagicMock()
    client.link_token_create.return_value = SimpleNamespace(
        link_token=LINK_TOKEN, expiration=datetime.now(UTC) + timedelta(hours=4)
    )
    client.item_public_token_exchange.return_value = SimpleNamespace(
        access_token=ACCESS_TOKEN, item_id="item_1"
    )
    client.accounts_get.return_value = SimpleNamespace(
        item=SimpleNamespace(institution_id="ins_109508", institution_name="First Platypus Bank"),
        accounts=[
            _plaid_account(),
            _plaid_account(
                account_id="acct_card",
                name="Plaid Credit Card",
                type_="credit",
                subtype="credit card",
                mask="3333",
                available=4590.0,
                current=410.0,
            ),
        ],
    )
    environments: list[str] = []

    def _factory(environment):
        environments.append(environment)
        return client

    # The first sync runs right after exchange; by default Plaid has nothing yet.
    client.transactions_sync.return_value = SimpleNamespace(
        added=[], modified=[], removed=[], accounts=[], next_cursor="cursor-0", has_more=False
    )
    monkeypatch.setattr(plaid_link, "plaid_client", _factory)
    monkeypatch.setattr(plaid_sync, "plaid_client", _factory)
    client.environments = environments
    return client


@pytest.fixture
def pro(auth_claims, user_factory):
    auth_claims["pla"] = "u:pro"
    return user_factory()
