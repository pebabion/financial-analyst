import datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.teller import Account, Balance, Enrollment, Transaction
from tests.conftest import TEST_USER_ID


def _seed_data(db: Session, user_id: str = TEST_USER_ID):
    """Create an enrollment with one account, balance, and transaction."""
    enrollment = Enrollment(
        id="enr_1",
        user_id=user_id,
        access_token="token_1",
        institution_id="inst_1",
        institution_name="Test Bank",
    )
    account = Account(
        id="acc_1",
        enrollment_id="enr_1",
        institution_id="inst_1",
        institution_name="Test Bank",
        name="Checking",
        type="depository",
        subtype="checking",
        currency="USD",
        last_four="1234",
        status="open",
        synced_at=datetime.datetime.now(datetime.UTC),
    )
    balance = Balance(
        account_id="acc_1",
        available=1000.00,
        ledger=1050.00,
        updated_at=datetime.datetime.now(datetime.UTC),
    )
    txn = Transaction(
        id="txn_1",
        account_id="acc_1",
        date=datetime.date(2026, 3, 1),
        description="Coffee Shop",
        amount=-4.50,
        status="posted",
        type="card_payment",
        category="food_and_drink",
        details={"counterparty": {"name": "Starbucks", "type": "organization"}},
        synced_at=datetime.datetime.now(datetime.UTC),
    )
    db.add(enrollment)
    db.flush()
    db.add_all([account, balance, txn])
    db.commit()


def test_list_accounts(client: TestClient, db: Session):
    _seed_data(db)
    resp = client.get("/api/teller/accounts")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["id"] == "acc_1"
    assert data[0]["institution"]["name"] == "Test Bank"


def test_list_accounts_empty(client: TestClient):
    resp = client.get("/api/teller/accounts")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_accounts_excludes_other_users(client: TestClient, db: Session):
    _seed_data(db, user_id="other_user")
    resp = client.get("/api/teller/accounts")
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_balances(client: TestClient, db: Session):
    _seed_data(db)
    resp = client.get("/api/teller/accounts/acc_1/balances")
    assert resp.status_code == 200
    data = resp.json()
    assert data["account_id"] == "acc_1"
    assert float(data["available"]) == 1000.00


def test_list_balances(client: TestClient, db: Session):
    _seed_data(db)
    resp = client.get("/api/teller/balances")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["account_id"] == "acc_1"
    assert float(data[0]["available"]) == 1000.00


def test_list_balances_empty(client: TestClient):
    resp = client.get("/api/teller/balances")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_balances_excludes_other_users(client: TestClient, db: Session):
    _seed_data(db, user_id="other_user")
    resp = client.get("/api/teller/balances")
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_balances_unauthorized(client: TestClient, db: Session):
    _seed_data(db, user_id="other_user")
    resp = client.get("/api/teller/accounts/acc_1/balances")
    assert resp.status_code == 404


def test_get_balances_not_found(client: TestClient):
    resp = client.get("/api/teller/accounts/acc_nonexistent/balances")
    assert resp.status_code == 404


def test_get_balances_authorized_but_missing(
    client: TestClient, enrollment_factory, account_factory
):
    """Account exists and is owned by the user, but has no balance row -> 404."""
    enr = enrollment_factory()
    account_factory(enr, id="acc_nobal", with_balance=False)
    resp = client.get("/api/teller/accounts/acc_nobal/balances")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Balance not found"


def test_list_transactions(client: TestClient, db: Session):
    _seed_data(db)
    resp = client.get("/api/teller/accounts/acc_1/transactions")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["description"] == "Coffee Shop"
    assert float(data[0]["amount"]) == -4.50


def test_list_transactions_unauthorized(client: TestClient, db: Session):
    _seed_data(db, user_id="other_user")
    resp = client.get("/api/teller/accounts/acc_1/transactions")
    assert resp.status_code == 404


def test_list_transactions_pagination(client: TestClient, db: Session):
    _seed_data(db)
    resp = client.get("/api/teller/accounts/acc_1/transactions?count=1&offset=0")
    assert resp.status_code == 200
    assert len(resp.json()) == 1

    resp = client.get("/api/teller/accounts/acc_1/transactions?count=1&offset=1")
    assert resp.status_code == 200
    assert len(resp.json()) == 0


def test_disconnected_enrollment_hides_accounts(client: TestClient, db: Session):
    _seed_data(db)
    # Disconnect the enrollment
    enrollment = db.query(Enrollment).filter(Enrollment.id == "enr_1").one()
    enrollment.disconnected_at = datetime.datetime.now(datetime.UTC)
    db.commit()

    resp = client.get("/api/teller/accounts")
    assert resp.status_code == 200
    assert resp.json() == []
