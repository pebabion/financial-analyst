from app.models.banking import Account, Balance, Enrollment, Transaction
from app.models.user import User


def test_user_model():
    assert User.__tablename__ == "users"
    assert {c.name for c in User.__table__.columns} == {
        "id",
        "email",
        "name",
        "stripe_customer_id",
        "plan",
        "plan_synced_at",
        "last_active_at",
    }


def test_enrollment_model():
    assert Enrollment.__tablename__ == "enrollments"
    columns = {c.name for c in Enrollment.__table__.columns}
    assert columns == {
        "id",
        "user_id",
        "institution_id",
        "institution_name",
        "created_at",
        "disconnected_at",
        "transactions_subscribed",
        "provider_authorization_id",
    }


def test_account_model():
    assert Account.__tablename__ == "accounts"
    # Verify FK to enrollments
    assert "balance_refresh_requested_at" in {c.name for c in Account.__table__.columns}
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
