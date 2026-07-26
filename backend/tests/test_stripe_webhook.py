"""Stripe webhook: signature wall, event dispatch, idempotent upserts."""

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
from app.models.banking import Account, Balance, Enrollment, ProviderAccount, Transaction
from tests.conftest import TEST_USER_ID

SECRET = "whsec_test_secret"
ACCOUNT_ID = "acc_hook1"
PROVIDER_ACCOUNT_ID = "fca_hook1"


def _signed_headers(payload: bytes, secret: str = SECRET) -> dict:
    timestamp = int(time.time())
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256)
    return {"Stripe-Signature": f"t={timestamp},v1={mac.hexdigest()}"}


def _event(event_type: str, account_id: str = PROVIDER_ACCOUNT_ID) -> bytes:
    return json.dumps(
        {
            "id": "evt_1",
            "object": "event",
            "api_version": "2026-06-30",
            "type": event_type,
            "data": {"object": {"id": account_id, "object": "financial_connections.account"}},
        }
    ).encode()


def _post(client, payload: bytes, headers: dict | None = None):
    # headers=None → properly signed; pass {} to omit the signature entirely.
    resolved = _signed_headers(payload) if headers is None else headers
    return client.post(
        "/api/stripe/webhook",
        content=payload,
        headers={"Content-Type": "application/json", **resolved},
    )


def _fc_txn(id: str, *, amount: int, status: str = "posted", transacted_at: int | None = None):
    return SimpleNamespace(
        id=id,
        amount=amount,
        currency="usd",
        description="ROCKET RIDES",
        status=status,
        transacted_at=transacted_at or int(datetime(2026, 7, 20, tzinfo=UTC).timestamp()),
    )


@pytest.fixture(autouse=True)
def webhook_secret(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", SECRET)


@pytest.fixture
def stripe_mock(monkeypatch):
    client = MagicMock()
    client.v1.financial_connections.transactions.list.return_value = SimpleNamespace(
        data=[_fc_txn("fctxn_1", amount=-1250)], has_more=False
    )
    client.v1.financial_connections.accounts.retrieve.return_value = SimpleNamespace(
        id=PROVIDER_ACCOUNT_ID,
        balance=SimpleNamespace(
            cash=SimpleNamespace(available={"usd": 200000}), current={"usd": 210000}
        ),
    )
    monkeypatch.setattr(stripe_sync, "stripe_client", lambda: client)
    return client


@pytest.fixture
def stripe_account(db, user_factory):
    user_factory(TEST_USER_ID)
    enrollment = Enrollment(
        id="fcsess_hook",
        user_id=TEST_USER_ID,
        institution_id="chase",
        institution_name="Chase",
    )
    account = Account(
        id=ACCOUNT_ID,
        enrollment_id=enrollment.id,
        institution_id="chase",
        institution_name="Chase",
        name="Checking",
        type="cash",
        subtype="checking",
        currency="USD",
        last_four="4242",
        status="active",
        synced_at=datetime(2026, 7, 1, tzinfo=UTC),
    )
    db.add(enrollment)
    db.flush()
    db.add(account)
    db.flush()
    db.add(
        ProviderAccount(
            id=PROVIDER_ACCOUNT_ID,
            account_id=account.id,
            status="active",
            is_current=True,
        )
    )
    db.commit()
    return account


class TestSignatureWall:
    def test_rejects_missing_and_forged_signatures(self, client, stripe_account, stripe_mock):
        payload = _event("financial_connections.account.refreshed_transactions")
        assert _post(client, payload, headers={}).status_code == 400
        forged = _signed_headers(payload, secret="whsec_wrong")
        assert _post(client, payload, headers=forged).status_code == 400
        stripe_mock.v1.financial_connections.transactions.list.assert_not_called()

    def test_accepts_valid_signature(self, client, stripe_account, stripe_mock):
        payload = _event("financial_connections.account.refreshed_transactions")
        assert _post(client, payload).status_code == 200


class TestRefreshedTransactions:
    def test_upserts_transactions_cents_to_dollars(self, client, db, stripe_account, stripe_mock):
        _post(client, _event("financial_connections.account.refreshed_transactions"))

        txn = db.get(Transaction, "fctxn_1")
        assert float(txn.amount) == -12.50
        assert txn.description == "ROCKET RIDES"
        assert txn.status == "posted"
        assert txn.date.isoformat() == "2026-07-20"
        assert txn.category is None
        db.refresh(stripe_account)
        assert stripe_account.synced_at.year == 2026

    def test_reprocessing_is_idempotent_and_voids_are_removed(
        self, client, db, stripe_account, stripe_mock
    ):
        _post(client, _event("financial_connections.account.refreshed_transactions"))
        assert db.query(Transaction).count() == 1

        # Second delivery: same txn now voided → row removed, no dupes.
        stripe_mock.v1.financial_connections.transactions.list.return_value = SimpleNamespace(
            data=[_fc_txn("fctxn_1", amount=-1250, status="void")], has_more=False
        )
        _post(client, _event("financial_connections.account.refreshed_transactions"))
        assert db.query(Transaction).count() == 0

    def test_paginates_past_one_page(self, client, db, stripe_account, stripe_mock):
        page1 = SimpleNamespace(data=[_fc_txn("fctxn_a", amount=-100)], has_more=True)
        page2 = SimpleNamespace(data=[_fc_txn("fctxn_b", amount=-200)], has_more=False)
        stripe_mock.v1.financial_connections.transactions.list.side_effect = [page1, page2]

        _post(client, _event("financial_connections.account.refreshed_transactions"))

        assert db.query(Transaction).count() == 2
        second_call = stripe_mock.v1.financial_connections.transactions.list.call_args_list[1]
        assert second_call.kwargs["params"]["starting_after"] == "fctxn_a"

    def test_unknown_account_is_acknowledged_without_sync(self, client, stripe_mock):
        resp = _post(
            client,
            _event("financial_connections.account.refreshed_transactions", "fca_ghost"),
        )
        assert resp.status_code == 200
        stripe_mock.v1.financial_connections.transactions.list.assert_not_called()

    def test_superseded_provider_events_are_ignored(self, client, db, stripe_account, stripe_mock):
        old_link = db.get(ProviderAccount, PROVIDER_ACCOUNT_ID)
        old_link.is_current = False
        db.add(
            ProviderAccount(
                id="fca_current",
                account_id=stripe_account.id,
                status="active",
                is_current=True,
            )
        )
        db.commit()

        response = _post(
            client,
            _event(
                "financial_connections.account.refreshed_transactions",
                account_id=PROVIDER_ACCOUNT_ID,
            ),
        )

        assert response.status_code == 200
        stripe_mock.v1.financial_connections.transactions.list.assert_not_called()

    def test_new_provider_snapshot_removes_overlap_but_keeps_unique_old_history(
        self, client, db, stripe_account, stripe_mock
    ):
        old_link = db.get(ProviderAccount, PROVIDER_ACCOUNT_ID)
        old_link.is_current = False
        db.add(
            ProviderAccount(
                id="fca_current",
                account_id=stripe_account.id,
                status="active",
                is_current=True,
            )
        )
        db.add_all(
            [
                Transaction(
                    id="fctxn_old_duplicate",
                    account_id=stripe_account.id,
                    provider_account_id=PROVIDER_ACCOUNT_ID,
                    date=datetime(2026, 7, 19, tzinfo=UTC).date(),
                    description="  Rocket   Rides ",
                    amount=-12.50,
                    status="posted",
                    category=None,
                    details=None,
                    synced_at=datetime.now(UTC),
                ),
                Transaction(
                    id="fctxn_old_unique",
                    account_id=stripe_account.id,
                    provider_account_id=PROVIDER_ACCOUNT_ID,
                    date=datetime(2025, 1, 1, tzinfo=UTC).date(),
                    description="OLD UNIQUE HISTORY",
                    amount=-90,
                    status="posted",
                    category=None,
                    details=None,
                    synced_at=datetime.now(UTC),
                ),
            ]
        )
        db.commit()
        stripe_mock.v1.financial_connections.transactions.list.return_value = SimpleNamespace(
            data=[_fc_txn("fctxn_current_copy", amount=-1250)],
            has_more=False,
        )

        _post(
            client,
            _event(
                "financial_connections.account.refreshed_transactions",
                account_id="fca_current",
            ),
        )

        assert db.get(Transaction, "fctxn_old_duplicate") is None
        assert db.get(Transaction, "fctxn_old_unique") is not None
        assert db.get(Transaction, "fctxn_current_copy") is not None


class TestBalanceAndConnectionEvents:
    def test_refreshed_balance_updates_row(self, client, db, stripe_account, stripe_mock):
        _post(client, _event("financial_connections.account.refreshed_balance"))
        balance = db.get(Balance, ACCOUNT_ID)
        assert float(balance.available) == 2000.00
        assert float(balance.ledger) == 2100.00

    def test_deactivation_tracks_account_health_without_disconnecting_enrollment(
        self, client, db, stripe_account, stripe_mock
    ):
        _post(client, _event("financial_connections.account.deactivated"))
        enrollment = db.get(Enrollment, "fcsess_hook")
        db.refresh(stripe_account)
        db.refresh(enrollment)
        assert stripe_account.status == "inactive"
        assert enrollment.disconnected_at is None

        _post(client, _event("financial_connections.account.reactivated"))
        db.refresh(stripe_account)
        db.refresh(enrollment)
        assert stripe_account.status == "active"
        assert enrollment.disconnected_at is None

    def test_terminal_disconnect_marks_account_and_enrollment(
        self, client, db, stripe_account, stripe_mock
    ):
        _post(client, _event("financial_connections.account.disconnected"))

        enrollment = db.get(Enrollment, "fcsess_hook")
        db.refresh(stripe_account)
        db.refresh(enrollment)
        assert stripe_account.status == "disconnected"
        assert enrollment.disconnected_at is not None

    def test_one_disconnected_account_does_not_hide_connected_siblings(
        self, client, db, stripe_account, stripe_mock
    ):
        sibling = Account(
            id="acc_hook2",
            enrollment_id=stripe_account.enrollment_id,
            institution_id="chase",
            institution_name="Chase",
            name="Savings",
            type="cash",
            subtype="savings",
            currency="USD",
            last_four="9999",
            status="active",
            synced_at=datetime(2026, 7, 1, tzinfo=UTC),
        )
        db.add(sibling)
        db.flush()
        db.add(
            ProviderAccount(
                id="fca_hook2",
                account_id=sibling.id,
                status="active",
                is_current=True,
            )
        )
        db.commit()

        _post(client, _event("financial_connections.account.disconnected"))
        enrollment = db.get(Enrollment, "fcsess_hook")
        db.refresh(enrollment)
        assert enrollment.disconnected_at is None

        _post(
            client,
            _event("financial_connections.account.disconnected", account_id="fca_hook2"),
        )
        db.refresh(enrollment)
        assert enrollment.disconnected_at is not None

    def test_processing_errors_are_acknowledged_not_500(self, client, stripe_account, stripe_mock):
        stripe_mock.v1.financial_connections.transactions.list.side_effect = RuntimeError(
            "api down"
        )
        resp = _post(client, _event("financial_connections.account.refreshed_transactions"))
        assert resp.status_code == 200

    def test_unrelated_events_are_acknowledged(self, client, stripe_mock):
        assert _post(client, _event("payment_intent.succeeded", "pi_1")).status_code == 200


class TestDisconnectedEnrollmentIsIgnored:
    def test_refresh_webhooks_write_nothing_after_disconnect(
        self, client, db, stripe_account, stripe_mock
    ):
        """Stripe can keep pushing refreshes after an app-side disconnect;
        they must not write zombie rows."""
        enrollment = db.get(Enrollment, stripe_account.enrollment_id)
        enrollment.disconnected_at = datetime.now(UTC)
        db.commit()

        assert (
            _post(
                client, _event("financial_connections.account.refreshed_transactions")
            ).status_code
            == 200
        )
        assert (
            _post(client, _event("financial_connections.account.refreshed_balance")).status_code
            == 200
        )

        assert db.get(Transaction, "fctxn_1") is None
        assert db.get(Balance, ACCOUNT_ID) is None
        stripe_mock.v1.financial_connections.transactions.list.assert_not_called()
        stripe_mock.v1.financial_connections.accounts.retrieve.assert_not_called()
