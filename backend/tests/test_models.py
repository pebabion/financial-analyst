from app.models.teller import Account, Balance, Enrollment, Transaction
from app.models.user import User


def test_user_model():
    assert User.__tablename__ == "users"
    assert {c.name for c in User.__table__.columns} == {
        "id",
        "email",
        "name",
        "teller_environment",
        "stripe_customer_id",
    }


def test_enrollment_model():
    assert Enrollment.__tablename__ == "enrollments"
    columns = {c.name for c in Enrollment.__table__.columns}
    assert columns == {
        "id",
        "user_id",
        "access_token",
        "institution_id",
        "institution_name",
        "environment",
        "provider",
        "created_at",
        "disconnected_at",
    }


def test_account_model():
    assert Account.__tablename__ == "accounts"
    # Verify FK to enrollments
    fks = {fk.target_fullname for fk in Account.__table__.foreign_keys}
    assert "enrollments.id" in fks


def test_balance_model():
    assert Balance.__tablename__ == "balances"
    fks = {fk.target_fullname for fk in Balance.__table__.foreign_keys}
    assert "accounts.id" in fks


def test_transaction_model():
    assert Transaction.__tablename__ == "transactions"
    fks = {fk.target_fullname for fk in Transaction.__table__.foreign_keys}
    assert "accounts.id" in fks
