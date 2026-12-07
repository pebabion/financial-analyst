"""Plaid transaction sync and webhooks.

Plaid is mocked at its API boundary with the shapes it returns: floats in
currency units, money *out* positive, a pending transaction that posts
arriving under a new id with the pending id in ``removed``.
"""

import hashlib
import json
import time
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

import app.services.plaid_webhooks as plaid_webhooks
from app.models.banking import Enrollment, PlaidItem, Transaction
from app.services.plaid_sync import sync_all_items, sync_item
from tests.plaid_fixtures import _api_error
from tests.test_plaid import _exchange


def _txn(transaction_id, amount, *, account_id="acct_checking", pending=False, name="Coffee"):
    return SimpleNamespace(
        transaction_id=transaction_id,
        account_id=account_id,
        amount=amount,
        date=date(2026, 12, 1),
        name=name,
        merchant_name=None,
        pending=pending,
    )


def _page(added=(), modified=(), removed=(), cursor="c1", has_more=False, accounts=()):
    return SimpleNamespace(
        added=list(added),
        modified=list(modified),
        removed=[SimpleNamespace(transaction_id=t, account_id="acct_checking") for t in removed],
        accounts=list(accounts),
        next_cursor=cursor,
        has_more=has_more,
    )


@pytest.fixture
def item(client, db, pro, plaid_mock):
    client.post("/api/plaid/link-token")
    _exchange(client)
    plaid_mock.transactions_sync.reset_mock()
    return db.get(PlaidItem, "item_1")


def _cursors(plaid_mock):
    return [c.args[0].get("cursor") for c in plaid_mock.transactions_sync.call_args_list]


class TestSync:
    def test_first_sync_runs_right_after_exchange(self, client, db, pro, plaid_mock):
        client.post("/api/plaid/link-token")
        _exchange(client)
        assert plaid_mock.transactions_sync.call_count == 1
        db.expire_all()
        assert db.get(PlaidItem, "item_1").transactions_cursor == "cursor-0"

    def test_stores_signed_amounts_and_status(self, db, item, plaid_mock):
        plaid_mock.transactions_sync.return_value = _page(
            added=[
                _txn("t_coffee", 4.5),
                _txn("t_pay", -2500.0, name="Payroll"),
                _txn("t_pending", 12.1, pending=True),
            ]
        )
        result = sync_item(db, item.id)

        assert (result.added, result.skipped) == (3, None)
        rows = {t.id: t for t in db.execute(select(Transaction)).scalars()}
        # Money out is negative in the app; Plaid sends it positive.
        assert rows["t_coffee"].amount == Decimal("-4.50")
        assert rows["t_pay"].amount == Decimal("2500.00")
        assert rows["t_pending"].amount == Decimal("-12.10")
        assert rows["t_pending"].status == "pending"
        assert rows["t_coffee"].status == "posted"
        assert rows["t_coffee"].category is None and rows["t_coffee"].details is None
        db.expire_all()
        assert db.get(PlaidItem, item.id).transactions_cursor == "c1"

    def test_resumes_from_the_saved_cursor_and_pages(self, db, item, plaid_mock):
        item.transactions_cursor = "saved"
        db.commit()
        plaid_mock.transactions_sync.side_effect = [
            _page(added=[_txn("t1", 1.0)], cursor="p1", has_more=True),
            _page(added=[_txn("t2", 2.0)], cursor="p2"),
        ]
        assert sync_item(db, item.id).added == 2
        assert _cursors(plaid_mock) == ["saved", "p1"]
        db.expire_all()
        assert db.get(PlaidItem, item.id).transactions_cursor == "p2"

    def test_restarts_when_data_changes_mid_pagination(self, db, item, plaid_mock):
        item.transactions_cursor = "start"
        db.commit()
        plaid_mock.transactions_sync.side_effect = [
            _page(added=[_txn("t1", 1.0)], cursor="p1", has_more=True),
            _api_error("TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION"),
            _page(added=[_txn("t1", 1.0), _txn("t2", 2.0)], cursor="done"),
        ]
        assert sync_item(db, item.id).added == 2
        assert _cursors(plaid_mock) == ["start", "p1", "start"]

    def test_posting_replaces_the_pending_row(self, db, item, plaid_mock):
        plaid_mock.transactions_sync.return_value = _page(added=[_txn("t_p", 9.0, pending=True)])
        sync_item(db, item.id)
        plaid_mock.transactions_sync.return_value = _page(
            added=[_txn("t_posted", 9.0)], removed=["t_p"], cursor="c2"
        )
        result = sync_item(db, item.id)

        assert (result.added, result.removed) == (1, 1)
        ids = set(db.execute(select(Transaction.id)).scalars())
        assert ids == {"t_posted"}

    def test_modified_updates_in_place(self, db, item, plaid_mock):
        plaid_mock.transactions_sync.return_value = _page(added=[_txn("t1", 5.0)])
        sync_item(db, item.id)
        plaid_mock.transactions_sync.return_value = _page(
            modified=[_txn("t1", 6.25, name="Coffee shop")], cursor="c2"
        )
        sync_item(db, item.id)
        db.expire_all()
        row = db.get(Transaction, "t1")
        assert (row.amount, row.description) == (Decimal("-6.25"), "Coffee shop")

    def test_login_required_flags_then_recovers(self, client, db, item, plaid_mock):
        plaid_mock.transactions_sync.side_effect = _api_error("ITEM_LOGIN_REQUIRED")
        assert sync_item(db, item.id).skipped == "ITEM_LOGIN_REQUIRED"
        assert client.get("/api/connections").json()[0]["state"] == "needs_attention"

        plaid_mock.transactions_sync.side_effect = None
        plaid_mock.transactions_sync.return_value = _page()
        assert sync_item(db, item.id).skipped is None
        assert client.get("/api/connections").json()[0]["state"] == "active"
        db.expire_all()
        assert db.get(PlaidItem, item.id).error_code is None

    def test_transient_errors_leave_state_alone(self, client, db, item, plaid_mock):
        plaid_mock.transactions_sync.side_effect = _api_error("INTERNAL_SERVER_ERROR", 500)
        assert sync_item(db, item.id).skipped == "INTERNAL_SERVER_ERROR"
        assert client.get("/api/connections").json()[0]["state"] == "active"

    def test_disconnected_items_are_not_synced(self, client, db, item, plaid_mock):
        client.delete(f"/api/connections/{item.enrollment_id}")
        plaid_mock.transactions_sync.reset_mock()
        assert sync_item(db, item.id).skipped == "disconnected"
        assert sync_all_items(db) == 0
        plaid_mock.transactions_sync.assert_not_called()

    def test_sync_all_covers_live_items(self, db, item, plaid_mock):
        plaid_mock.transactions_sync.return_value = _page(added=[_txn("t1", 1.0)])
        assert sync_all_items(db) == 1
        assert db.get(Transaction, "t1") is not None


# ─── Webhooks ──────────────────────────────────────────────────────

KID = "kid-test"


@pytest.fixture
def signer(plaid_mock, monkeypatch):
    """Sign webhooks the way Plaid does, and serve the public key."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key()))
    plaid_mock.webhook_verification_key_get.return_value = SimpleNamespace(
        key=SimpleNamespace(
            to_dict=lambda: {**jwk, "alg": "ES256", "kid": KID, "use": "sig", "expired_at": None}
        )
    )
    monkeypatch.setattr(plaid_webhooks, "plaid_client", lambda environment: plaid_mock)
    monkeypatch.setattr(plaid_webhooks, "_key_cache", {})

    def _sign(body: bytes, *, iat=None, kid=KID, key=private_key):
        claims = {
            "iat": int(time.time()) if iat is None else iat,
            "request_body_sha256": hashlib.sha256(body).hexdigest(),
        }
        return jwt.encode(claims, key, algorithm="ES256", headers={"kid": kid})

    return _sign


def _body(code="SYNC_UPDATES_AVAILABLE", type_="TRANSACTIONS", item_id="item_1", **extra):
    return json.dumps(
        {
            "webhook_type": type_,
            "webhook_code": code,
            "item_id": item_id,
            "environment": "sandbox",
            **extra,
        }
    ).encode()


def _post(client, body, token):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Plaid-Verification"] = token
    return client.post("/api/plaid/webhook", content=body, headers=headers)


class TestWebhook:
    def test_signed_sync_webhook_pulls_transactions(self, client, db, item, plaid_mock, signer):
        plaid_mock.transactions_sync.return_value = _page(added=[_txn("t1", 3.0)])
        body = _body()
        response = _post(client, body, signer(body))

        assert response.status_code == 200
        db.expire_all()
        assert db.get(Transaction, "t1").amount == Decimal("-3.00")

    def test_unsigned_is_rejected(self, client, item, plaid_mock):
        assert _post(client, _body(), None).status_code == 401
        plaid_mock.transactions_sync.assert_not_called()

    def test_wrong_key_is_rejected(self, client, item, plaid_mock, signer):
        body = _body()
        other = ec.generate_private_key(ec.SECP256R1())
        assert _post(client, body, signer(body, key=other)).status_code == 401
        plaid_mock.transactions_sync.assert_not_called()

    def test_stale_webhook_is_rejected(self, client, item, plaid_mock, signer):
        body = _body()
        token = signer(body, iat=int(time.time()) - 600)
        assert _post(client, body, token).status_code == 401

    def test_body_swap_is_rejected(self, client, item, plaid_mock, signer):
        token = signer(_body())
        forged = _body(code="ERROR", type_="ITEM", error={"error_code": "ITEM_LOGIN_REQUIRED"})
        assert _post(client, forged, token).status_code == 401

    def test_hs256_is_rejected(self, client, item, plaid_mock, signer):
        body = _body()
        claims = {"iat": int(time.time()), "request_body_sha256": hashlib.sha256(body).hexdigest()}
        token = jwt.encode(claims, "secret-at-least-32-bytes-long-xx", algorithm="HS256")
        assert _post(client, body, token).status_code == 401

    def test_item_error_flags_the_connection(self, client, db, item, plaid_mock, signer):
        body = _body(code="ERROR", type_="ITEM", error={"error_code": "ITEM_LOGIN_REQUIRED"})
        assert _post(client, body, signer(body)).status_code == 200
        assert client.get("/api/connections").json()[0]["state"] == "needs_attention"

        body = _body(code="LOGIN_REPAIRED", type_="ITEM")
        assert _post(client, body, signer(body)).status_code == 200
        assert client.get("/api/connections").json()[0]["state"] == "active"

    def test_unknown_item_is_acknowledged_and_ignored(self, client, db, item, plaid_mock, signer):
        body = _body(item_id="item_nope")
        assert _post(client, body, signer(body)).status_code == 200
        plaid_mock.transactions_sync.assert_not_called()

    def test_signing_key_is_cached(self, client, item, plaid_mock, signer):
        for _ in range(2):
            body = _body(code="WEBHOOK_UPDATE_ACKNOWLEDGED", type_="ITEM")
            assert _post(client, body, signer(body)).status_code == 200
        assert plaid_mock.webhook_verification_key_get.call_count == 1


def test_disconnect_after_sync_keeps_enrollment_readable(client, db, item, plaid_mock):
    plaid_mock.transactions_sync.return_value = _page(added=[_txn("t1", 1.0)])
    sync_item(db, item.id)
    assert client.delete(f"/api/connections/{item.enrollment_id}").status_code == 204
    db.expire_all()
    assert db.get(Enrollment, item.enrollment_id).disconnected_at is not None
