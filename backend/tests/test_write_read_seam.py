"""Write-path → read-path integration: rows written by the real Stripe sync
services must serialize through every banking read endpoint.

This is the seam the 2026-07 prod 500 lived in. API tests seeded hand-built
rows while sync tests verified via the ORM, so each layer passed against its
own private idea of what a row looks like — and those ideas had drifted.
These tests run the real webhook→sync write path over HTTP, then read the
same rows back through every GET endpoint. If a sync service starts writing
a shape a response schema rejects, this file fails before prod does.
"""

import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import app.services.stripe_sync as stripe_sync
from app.core.config import settings
from tests.conftest import TEST_USER_ID

SECRET = "whsec_seam_secret"
ACCOUNT_ID = "fca_seam1"


def _signed(payload: bytes) -> dict:
    timestamp = int(time.time())
    mac = hmac.new(SECRET.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256)
    return {"Stripe-Signature": f"t={timestamp},v1={mac.hexdigest()}"}


def _webhook(client, event_type: str, account_id: str = ACCOUNT_ID):
    payload = json.dumps(
        {
            "id": "evt_seam",
            "object": "event",
            "type": event_type,
            "data": {"object": {"id": account_id, "object": "financial_connections.account"}},
        }
    ).encode()
    resp = client.post(
        "/api/stripe/webhook",
        content=payload,
        headers={"Content-Type": "application/json", **_signed(payload)},
    )
    assert resp.status_code == 200
    return resp


def _fc_txn(id: str, *, amount: int, status: str = "posted", description: str = "ROCKET RIDES"):
    return SimpleNamespace(
        id=id,
        amount=amount,
        currency="usd",
        description=description,
        status=status,
        transacted_at=int(datetime(2026, 7, 20, tzinfo=UTC).timestamp()),
    )


@pytest.fixture(autouse=True)
def webhook_secret(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", SECRET)


@pytest.fixture
def stripe_mock(monkeypatch):
    """Stripe returns what Stripe actually returns: cents, no type/category."""
    client = MagicMock()
    client.v1.financial_connections.transactions.list.return_value = SimpleNamespace(
        data=[
            _fc_txn("fctxn_seam1", amount=-1250),
            _fc_txn("fctxn_seam2", amount=250000, description="PAYROLL"),
            _fc_txn("fctxn_seam3", amount=-450, status="pending", description="COFFEE"),
        ],
        has_more=False,
    )
    client.v1.financial_connections.accounts.retrieve.return_value = SimpleNamespace(
        id=ACCOUNT_ID,
        balance=SimpleNamespace(
            cash=SimpleNamespace(available={"usd": 123456}), current={"usd": 120000}
        ),
    )
    monkeypatch.setattr(stripe_sync, "stripe_client", lambda: client)
    return client


@pytest.fixture
def linked_account(user_factory, enrollment_factory, account_factory):
    user_factory(TEST_USER_ID)
    enrollment = enrollment_factory(institution_name="Chase")
    return account_factory(enrollment, id=ACCOUNT_ID, type="cash", name="Checking")


class TestSyncedRowsServeThroughEveryEndpoint:
    def test_transactions_sync_then_get(self, client, linked_account, stripe_mock):
        _webhook(client, "financial_connections.account.refreshed_transactions")

        resp = client.get(f"/api/banking/accounts/{ACCOUNT_ID}/transactions")
        assert resp.status_code == 200
        txns = {t["id"]: t for t in resp.json()}
        assert set(txns) == {"fctxn_seam1", "fctxn_seam2", "fctxn_seam3"}
        assert float(txns["fctxn_seam1"]["amount"]) == -12.50
        assert float(txns["fctxn_seam2"]["amount"]) == 2500.00
        assert txns["fctxn_seam3"]["status"] == "pending"
        # Stripe carries no enrichment; the wire must say so, not 500.
        assert txns["fctxn_seam1"]["category"] is None
        assert txns["fctxn_seam1"]["details"] is None
        assert "type" not in txns["fctxn_seam1"]

    def test_balance_sync_then_get_both_endpoints(self, client, linked_account, stripe_mock):
        _webhook(client, "financial_connections.account.refreshed_balance")

        single = client.get(f"/api/banking/accounts/{ACCOUNT_ID}/balances")
        assert single.status_code == 200
        assert float(single.json()["available"]) == 1234.56
        assert float(single.json()["ledger"]) == 1200.00
        assert datetime.fromisoformat(single.json()["updated_at"]).tzinfo is not None

        listing = client.get("/api/banking/balances")
        assert listing.status_code == 200
        (row,) = listing.json()
        assert row["account_id"] == ACCOUNT_ID
        assert float(row["available"]) == 1234.56
        assert datetime.fromisoformat(row["updated_at"]).tzinfo is not None

    def test_null_heavy_balance_serializes(self, client, linked_account, stripe_mock):
        """Stripe omits cash/current for some account types — NULLs must serve."""
        stripe_mock.v1.financial_connections.accounts.retrieve.return_value = SimpleNamespace(
            id=ACCOUNT_ID, balance=SimpleNamespace(cash=None, current=None)
        )
        _webhook(client, "financial_connections.account.refreshed_balance")

        single = client.get(f"/api/banking/accounts/{ACCOUNT_ID}/balances")
        assert single.status_code == 200
        assert single.json()["available"] is None
        assert single.json()["ledger"] is None

        listing = client.get("/api/banking/balances")
        assert listing.status_code == 200
        assert listing.json()[0]["ledger"] is None

    def test_voided_transaction_disappears_from_the_api(self, client, linked_account, stripe_mock):
        _webhook(client, "financial_connections.account.refreshed_transactions")
        stripe_mock.v1.financial_connections.transactions.list.return_value = SimpleNamespace(
            data=[_fc_txn("fctxn_seam1", amount=-1250, status="void")], has_more=False
        )
        _webhook(client, "financial_connections.account.refreshed_transactions")

        resp = client.get(f"/api/banking/accounts/{ACCOUNT_ID}/transactions")
        assert resp.status_code == 200
        assert "fctxn_seam1" not in {t["id"] for t in resp.json()}

    def test_accounts_list_serves_the_linked_account(self, client, linked_account, stripe_mock):
        resp = client.get("/api/banking/accounts")
        assert resp.status_code == 200
        (account,) = resp.json()
        assert account["id"] == ACCOUNT_ID
        assert account["institution"] == {"id": "inst_1", "name": "Chase"}
