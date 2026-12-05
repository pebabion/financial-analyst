"""Write path → read path: rows written by the real Plaid exchange, served by
the real GET endpoints.

The 2026-07 prod 500 came from a sync that wrote NULLs a response schema
required, while each side was tested only against its own fixtures. These
tests run the two together. Plaid is mocked at its API boundary only, with the
shapes Plaid actually returns (floats in currency units, nullable balances).

Transactions join this seam with the Plaid sync PR.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet

import app.services.plaid_link as plaid_link
from app.core.config import settings


def _account(account_id, name, type_, subtype, mask, available, current):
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
            last_updated_datetime=None,
        ),
    )


@pytest.fixture
def plaid(monkeypatch, auth_claims, user_factory):
    for name, value in {
        "PLAID_CLIENT_ID": "client",
        "PLAID_ENV": "sandbox",
        "PLAID_SANDBOX_SECRET": "secret",
        "PLAID_TOKEN_ENCRYPTION_KEYS": Fernet.generate_key().decode(),
        "PLAID_WEBHOOK_URL": "",
        "PLAID_REDIRECT_URI": "",
    }.items():
        monkeypatch.setattr(settings, name, value)
    auth_claims["pla"] = "u:pro"
    user_factory()

    client = MagicMock()
    client.link_token_create.return_value = SimpleNamespace(
        link_token="link-seam", expiration=datetime.now(UTC) + timedelta(hours=4)
    )
    client.item_public_token_exchange.return_value = SimpleNamespace(
        access_token="access-seam", item_id="item_seam"
    )
    client.accounts_get.return_value = SimpleNamespace(
        item=SimpleNamespace(institution_id="ins_1", institution_name="Seam Bank"),
        accounts=[
            _account("p_chk", "Checking", "depository", "checking", "0001", 1234.56, 1300.0),
            _account("p_card", "Card", "credit", "credit card", "0002", 900.0, 100.25),
            # Plaid can omit both figures; the wire must carry NULLs, not 500.
            _account("p_loan", "Loan", "loan", "student", None, None, None),
        ],
    )
    monkeypatch.setattr(plaid_link, "plaid_client", lambda environment: client)
    return client


@pytest.fixture
def linked(client, plaid):
    client.post("/api/plaid/link-token")
    response = client.post(
        "/api/plaid/exchange", json={"link_token": "link-seam", "public_token": "public-seam"}
    )
    assert response.status_code == 201
    return response.json()


class TestPlaidExchangeThenGet:
    def test_accounts_list_serves_what_exchange_wrote(self, client, linked):
        response = client.get("/api/banking/accounts")
        assert response.status_code == 200
        by_name = {a["name"]: a for a in response.json()}
        assert set(by_name) == {"Checking", "Card", "Loan"}
        assert by_name["Checking"]["type"] == "cash"
        assert by_name["Card"]["subtype"] == "credit_card"
        assert by_name["Loan"]["last_four"] == ""
        assert all(a["institution"]["name"] == "Seam Bank" for a in by_name.values())

    def test_balances_serve_on_both_endpoints(self, client, linked):
        accounts = {a["name"]: a["id"] for a in client.get("/api/banking/accounts").json()}
        listed = {b["account_id"]: b for b in client.get("/api/banking/balances").json()}

        checking = client.get(f"/api/banking/accounts/{accounts['Checking']}/balances")
        assert checking.status_code == 200
        assert float(checking.json()["available"]) == 1234.56
        assert float(listed[accounts["Checking"]]["ledger"]) == 1300.0
        # Owed is negative; a card's remaining credit is not the holder's money.
        assert float(listed[accounts["Card"]]["ledger"]) == -100.25
        assert listed[accounts["Card"]]["available"] is None

    def test_null_heavy_balance_serializes(self, client, linked):
        accounts = {a["name"]: a["id"] for a in client.get("/api/banking/accounts").json()}
        response = client.get(f"/api/banking/accounts/{accounts['Loan']}/balances")
        assert response.status_code == 200
        assert response.json()["available"] is None
        assert response.json()["ledger"] is None

    def test_connections_list_serves_the_new_connection(self, client, linked):
        connections = client.get("/api/connections").json()
        assert [c["id"] for c in connections] == [linked["id"]]
        assert connections[0]["state"] == "active"
        assert connections[0]["recovery_action"] is None
