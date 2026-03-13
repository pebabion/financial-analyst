from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.database import get_db
from app.models.teller import Account, Balance, Transaction
from app.schemas.teller import (
    AccountResponse,
    BalanceResponse,
    InstitutionResponse,
    TransactionResponse,
)

router = APIRouter(prefix="/teller", tags=["teller"])


@router.get("/accounts", response_model=list[AccountResponse])
def list_accounts(user_id: str = CurrentUserId, db: Session = Depends(get_db)):
    accounts = db.query(Account).order_by(Account.institution_name, Account.name).all()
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


@router.get("/accounts/{account_id}/balances", response_model=BalanceResponse)
def get_balances(
    account_id: str, user_id: str = CurrentUserId, db: Session = Depends(get_db)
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
    account_id: str,
    count: int = Query(default=100),
    offset: int = Query(default=0),
    user_id: str = CurrentUserId,
    db: Session = Depends(get_db),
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
            type=t.type,
            category=t.category,
            details=t.details,
        )
        for t in txns
    ]
