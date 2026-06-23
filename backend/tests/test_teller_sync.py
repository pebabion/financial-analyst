"""Integration tests for the Teller sync service (app/services/teller_sync.py).

The Teller HTTP API is mocked with respx; the service's own DB session is
pointed at the test database via the `sync_uses_test_db` fixture.
"""

import base64
import datetime

import httpx
import respx

from app.models.teller import Account, Balance, Transaction
from app.services.teller_sync import sync_all

TELLER = "https://api.teller.io"


def _account_json(account_id: str = "acc_1", enrollment_id: str = "enr_1") -> dict:
    return {
        "id": account_id,
        "enrollment_id": enrollment_id,
        "institution": {"id": "inst_1", "name": "Test Bank"},
        "name": "Checking",
        "type": "depository",
        "subtype": "checking",
        "currency": "USD",
        "last_four": "1234",
        "status": "open",
    }


def _balance_json(account_id: str = "acc_1") -> dict:
    return {"account_id": account_id, "available": "1000.00", "ledger": "1050.00"}


def _txn_json(txn_id: str, account_id: str = "acc_1") -> dict:
    return {
        "id": txn_id,
        "account_id": account_id,
        "date": "2026-03-01",
        "description": "Coffee Shop",
        "amount": "-4.50",
        "status": "posted",
        "type": "card_payment",
        "category": "food_and_drink",
        "details": None,
    }


def _basic_auth(token: str) -> str:
    return "Basic " + base64.b64encode(f"{token}:".encode()).decode()


@respx.mock
def test_sync_creates_accounts_balances_transactions(db, enrollment_factory, sync_uses_test_db):
    enrollment_factory(id="enr_1", access_token="tok_1")
    respx.get(f"{TELLER}/accounts").mock(return_value=httpx.Response(200, json=[_account_json()]))
    respx.get(f"{TELLER}/accounts/acc_1/balances").mock(
        return_value=httpx.Response(200, json=_balance_json())
    )
    respx.get(f"{TELLER}/accounts/acc_1/transactions").mock(
        return_value=httpx.Response(200, json=[_txn_json("txn_1")])
    )

    sync_all()

    db.expire_all()
    assert db.query(Account).count() == 1
    assert db.get(Account, "acc_1").name == "Checking"
    assert float(db.get(Balance, "acc_1").available) == 1000.00
    assert db.query(Transaction).count() == 1
    assert db.get(Transaction, "txn_1").description == "Coffee Shop"


@respx.mock
def test_sync_sends_enrollment_access_token(db, enrollment_factory, sync_uses_test_db):
    enrollment_factory(id="enr_1", access_token="secret_tok")
    route = respx.get(f"{TELLER}/accounts").mock(return_value=httpx.Response(200, json=[]))

    sync_all()

    assert route.called
    assert route.calls.last.request.headers["authorization"] == _basic_auth("secret_tok")


@respx.mock
def test_sync_paginates_transactions(db, enrollment_factory, sync_uses_test_db):
    enrollment_factory(id="enr_1")
    respx.get(f"{TELLER}/accounts").mock(return_value=httpx.Response(200, json=[_account_json()]))
    respx.get(f"{TELLER}/accounts/acc_1/balances").mock(
        return_value=httpx.Response(200, json=_balance_json())
    )
    page1 = [_txn_json(f"txn_{i}") for i in range(500)]  # full page -> triggers another fetch
    page2 = [_txn_json("txn_last")]

    def _txns(request: httpx.Request) -> httpx.Response:
        from_id = request.url.params.get("from_id")
        return httpx.Response(200, json=page2 if from_id else page1)

    respx.get(f"{TELLER}/accounts/acc_1/transactions").mock(side_effect=_txns)

    sync_all()

    db.expire_all()
    assert db.query(Transaction).count() == 501


@respx.mock
def test_sync_skips_balance_on_non_200(db, enrollment_factory, sync_uses_test_db):
    enrollment_factory(id="enr_1")
    respx.get(f"{TELLER}/accounts").mock(return_value=httpx.Response(200, json=[_account_json()]))
    respx.get(f"{TELLER}/accounts/acc_1/balances").mock(return_value=httpx.Response(404))
    respx.get(f"{TELLER}/accounts/acc_1/transactions").mock(
        return_value=httpx.Response(200, json=[])
    )

    sync_all()

    db.expire_all()
    assert db.query(Account).count() == 1
    assert db.query(Balance).count() == 0


@respx.mock
def test_sync_stops_transactions_on_non_200(db, enrollment_factory, sync_uses_test_db):
    enrollment_factory(id="enr_1")
    respx.get(f"{TELLER}/accounts").mock(return_value=httpx.Response(200, json=[_account_json()]))
    respx.get(f"{TELLER}/accounts/acc_1/balances").mock(
        return_value=httpx.Response(200, json=_balance_json())
    )
    respx.get(f"{TELLER}/accounts/acc_1/transactions").mock(return_value=httpx.Response(500))

    sync_all()

    db.expire_all()
    assert db.query(Account).count() == 1
    assert db.query(Transaction).count() == 0


@respx.mock
def test_sync_is_idempotent_and_updates(db, enrollment_factory, sync_uses_test_db):
    enrollment_factory(id="enr_1")
    accounts = respx.get(f"{TELLER}/accounts")
    accounts.mock(return_value=httpx.Response(200, json=[_account_json()]))
    respx.get(f"{TELLER}/accounts/acc_1/balances").mock(
        return_value=httpx.Response(200, json=_balance_json())
    )
    respx.get(f"{TELLER}/accounts/acc_1/transactions").mock(
        return_value=httpx.Response(200, json=[_txn_json("txn_1")])
    )

    sync_all()
    # Second run with a changed account name -> upsert, not duplicate.
    renamed = _account_json()
    renamed["name"] = "Renamed Checking"
    accounts.mock(return_value=httpx.Response(200, json=[renamed]))
    sync_all()

    db.expire_all()
    assert db.query(Account).count() == 1
    assert db.get(Account, "acc_1").name == "Renamed Checking"
    assert db.query(Transaction).count() == 1


def test_sync_skips_disconnected_enrollments(db, enrollment_factory, sync_uses_test_db):
    enrollment_factory(id="enr_off", disconnected_at=datetime.datetime.now(datetime.UTC))
    with respx.mock:
        # No routes registered: any HTTP call would raise, proving none happen.
        sync_all()

    db.expire_all()
    assert db.query(Account).count() == 0


@respx.mock
def test_sync_isolates_failing_enrollment(db, enrollment_factory, sync_uses_test_db):
    """One enrollment erroring must not abort the rest of the batch (#11)."""
    enrollment_factory(id="enr_bad", access_token="bad")
    enrollment_factory(id="enr_good", access_token="good")

    def _accounts(request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") == _basic_auth("bad"):
            return httpx.Response(500)
        return httpx.Response(
            200, json=[_account_json(account_id="acc_good", enrollment_id="enr_good")]
        )

    respx.get(f"{TELLER}/accounts").mock(side_effect=_accounts)
    respx.get(f"{TELLER}/accounts/acc_good/balances").mock(
        return_value=httpx.Response(200, json=_balance_json("acc_good"))
    )
    respx.get(f"{TELLER}/accounts/acc_good/transactions").mock(
        return_value=httpx.Response(200, json=[])
    )

    sync_all()  # must not raise

    db.expire_all()
    assert db.get(Account, "acc_good") is not None


@respx.mock
def test_sync_skips_live_enrollment_without_certs(
    db, enrollment_factory, sync_uses_test_db, monkeypatch
):
    """A live enrollment is skipped cleanly when certs aren't configured, while
    sandbox enrollments still sync (keeps Demo working before Workstream A)."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "TELLER_CERT_PATH", "")
    monkeypatch.setattr(settings, "TELLER_KEY_PATH", "")
    enrollment_factory(id="enr_sand", access_token="sand", environment="sandbox")
    enrollment_factory(id="enr_live", access_token="live", environment="production")

    # Only the sandbox enrollment should ever reach the API.
    def _accounts(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=[_account_json(account_id="acc_sand", enrollment_id="enr_sand")]
        )

    respx.get(f"{TELLER}/accounts").mock(side_effect=_accounts)
    respx.get(f"{TELLER}/accounts/acc_sand/balances").mock(
        return_value=httpx.Response(200, json=_balance_json("acc_sand"))
    )
    respx.get(f"{TELLER}/accounts/acc_sand/transactions").mock(
        return_value=httpx.Response(200, json=[])
    )

    sync_all()  # must not raise even though live certs are missing

    db.expire_all()
    assert db.get(Account, "acc_sand") is not None
    assert db.query(Account).count() == 1  # live enrollment produced nothing
