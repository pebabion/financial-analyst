from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.banking import Account, ProviderAccount, Transaction
from scripts.seed_e2e import (
    ACCOUNT_ID,
    PROVIDER_ACCOUNT_ID,
    TRANSACTIONS,
    seed,
)


def test_seed_uses_stable_account_and_provider_link(db: Session):
    seed(db, "user_e2e_seed", "e2e@example.com")

    account = db.get(Account, ACCOUNT_ID)
    provider_account = db.get(ProviderAccount, PROVIDER_ACCOUNT_ID)
    transactions = db.scalars(select(Transaction).where(Transaction.account_id == ACCOUNT_ID)).all()

    assert account is not None
    assert provider_account is not None
    assert provider_account.account_id == account.id
    assert provider_account.is_current is True
    assert len(transactions) == len(TRANSACTIONS)
    assert {transaction.provider_account_id for transaction in transactions} == {
        PROVIDER_ACCOUNT_ID
    }


def test_seed_is_idempotent(db: Session):
    seed(db, "user_e2e_seed", "e2e@example.com")
    seed(db, "user_e2e_seed", "e2e@example.com")

    assert db.scalar(
        select(func.count()).select_from(Transaction).where(Transaction.account_id == ACCOUNT_ID)
    ) == len(TRANSACTIONS)
