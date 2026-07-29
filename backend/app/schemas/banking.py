from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class InstitutionResponse(BaseModel):
    id: str
    name: str


class EnrollmentResponse(BaseModel):
    id: str
    institution_name: str
    created_at: datetime
    disconnected_at: datetime | None
    state: Literal["active", "needs_attention", "disconnected"]
    recovery_action: Literal["relink", "reconnect"] | None


class AccountResponse(BaseModel):
    id: str
    enrollment_id: str
    institution: InstitutionResponse
    name: str
    type: str
    subtype: str
    currency: str
    last_four: str
    status: str


class BalanceResponse(BaseModel):
    account_id: str
    available: Decimal | None
    ledger: Decimal | None
    updated_at: datetime


class TransactionResponse(BaseModel):
    id: str
    account_id: str
    date: str
    description: str
    amount: Decimal
    status: str
    category: str | None
    details: dict | None
