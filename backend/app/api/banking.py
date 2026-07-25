from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.authorization import AuthorizedAccount, UserAccountIds
from app.core.database import CurrentDB
from app.models.banking import Account, Balance, Transaction
from app.schemas.banking import (
    AccountResponse,
    BalanceResponse,
    InstitutionResponse,
    TransactionResponse,
)
from app.services.stripe_refresh import refresh_balances_if_stale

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
    background: BackgroundTasks,
    user_id: str = CurrentUserId,
    account_ids: list[str] = UserAccountIds,
    db: Session = CurrentDB,
):
    """All balances for the current user's accounts, for at-a-glance totals.

    Serves what we already have, then asks Stripe for anything stale *after*
    the response is sent. Refreshes are billed per call and land asynchronously
    via webhook, so there is nothing to gain by making the user wait: this read
    is what tells us the numbers are worth paying to refresh at all.
    """
    background.add_task(refresh_balances_if_stale, user_id)
    balances = db.query(Balance).filter(Balance.account_id.in_(account_ids)).all()
    return [
        BalanceResponse(account_id=b.account_id, available=b.available, ledger=b.ledger)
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
