from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.authorization import AuthorizedAccount, UserAccountIds
from app.core.clock import as_utc
from app.core.database import CurrentDB
from app.models.banking import Account, Balance, Transaction
from app.schemas.banking import (
    AccountResponse,
    BalanceResponse,
    InstitutionResponse,
    TransactionResponse,
)

router = APIRouter(prefix="/banking", tags=["banking"])


@router.get("/accounts", response_model=list[AccountResponse])
def list_accounts(
    account_ids: list[str] = UserAccountIds,
    db: Session = CurrentDB,
):
    accounts = (
        db.query(Account)
        .filter(Account.id.in_(account_ids))
        .order_by(Account.institution_name, Account.name)
        .all()
    )
    return [
        AccountResponse(
            id=a.id,
            enrollment_id=a.enrollment_id,
            institution=InstitutionResponse(id=a.institution_id, name=a.institution_name),
            name=a.name,
            type=a.type,
            subtype=a.subtype,
            currency=a.currency,
            last_four=a.last_four,
            status=a.status,
        )
        for a in accounts
    ]


@router.get("/balances", response_model=list[BalanceResponse])
def list_balances(
    account_ids: list[str] = UserAccountIds,
    db: Session = CurrentDB,
):
    """Stored balances for the current user's accounts.

    Reads never trigger a paid provider operation. A separate maintenance
    worker refreshes eligible accounts, and ``updated_at`` lets clients say
    exactly how fresh each stored value is.
    """
    balances = db.query(Balance).filter(Balance.account_id.in_(account_ids)).all()
    return [
        BalanceResponse(
            account_id=b.account_id,
            available=b.available,
            ledger=b.ledger,
            updated_at=as_utc(b.updated_at),
        )
        for b in balances
    ]


@router.get("/accounts/{account_id}/balances", response_model=BalanceResponse)
def get_balances(
    account_id: str = AuthorizedAccount,
    db: Session = CurrentDB,
):
    balance = db.query(Balance).filter(Balance.account_id == account_id).first()
    if not balance:
        raise HTTPException(status_code=404, detail="Balance not found")
    return BalanceResponse(
        account_id=balance.account_id,
        available=balance.available,
        ledger=balance.ledger,
        updated_at=as_utc(balance.updated_at),
    )


@router.get("/accounts/{account_id}/transactions", response_model=list[TransactionResponse])
def list_transactions(
    count: int = Query(default=100),
    offset: int = Query(default=0),
    account_id: str = AuthorizedAccount,
    db: Session = CurrentDB,
):
    txns = (
        db.query(Transaction)
        .filter(Transaction.account_id == account_id)
        .order_by(desc(Transaction.date))
        .offset(offset)
        .limit(count)
        .all()
    )
    return [
        TransactionResponse(
            id=t.id,
            account_id=t.account_id,
            date=t.date.isoformat(),
            description=t.description,
            amount=t.amount,
            status=t.status,
            category=t.category,
            details=t.details,
        )
        for t in txns
    ]
