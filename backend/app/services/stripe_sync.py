"""Webhook-driven sync for Stripe Financial Connections accounts.

Stripe auto-refreshes subscribed accounts (~daily) and tells us when data is
fresh (``refreshed_transactions`` / ``refreshed_balance``); these functions
pull the fresh data and upsert it into the same tables Teller populated —
the agent/RLS layer is provider-agnostic.
"""

import logging
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.stripe_fc import stripe_client, usd_minor_units
from app.models.banking import Account, Balance, Enrollment, Transaction

logger = logging.getLogger(__name__)

CENTS = 100
_PAGE = 100


def _syncable_account(db: Session, account_id: str, event: str) -> Account | None:
    """The account, unless unknown or its enrollment was disconnected —
    Stripe may keep pushing refreshes after a user disconnects app-side;
    those must not write zombie rows."""
    account = db.get(Account, account_id)
    if account is None:
        logger.warning("%s for unknown account %s", event, account_id)
        return None
    enrollment = db.get(Enrollment, account.enrollment_id)
    if enrollment is not None and enrollment.disconnected_at is not None:
        logger.info("%s ignored: enrollment disconnected for %s", event, account_id)
        return None
    return account


def sync_transactions(db: Session, account_id: str) -> int:
    """Upsert all of Stripe's transactions for one account. Returns count."""
    if _syncable_account(db, account_id, "refreshed_transactions") is None:
        return 0

    client = stripe_client()
    synced = 0
    now = datetime.now(UTC)
    starting_after: str | None = None
    while True:
        params: dict = {"account": account_id, "limit": _PAGE}
        if starting_after:
            params["starting_after"] = starting_after
        page = client.v1.financial_connections.transactions.list(params=params)
        for txn in page.data:
            _upsert_transaction(db, account_id, txn, now)
            synced += 1
        if not page.has_more or not page.data:
            break
        starting_after = page.data[-1].id

    account = db.get(Account, account_id)
    account.synced_at = now
    db.commit()
    return synced


def _upsert_transaction(db: Session, account_id: str, txn, now: datetime) -> None:
    row = db.get(Transaction, txn.id)
    # Voided transactions disappear from the ledger; drop ours if present.
    if txn.status == "void":
        if row is not None:
            db.delete(row)
        return
    if row is None:
        row = Transaction(id=txn.id, account_id=account_id)
        db.add(row)
    row.date = datetime.fromtimestamp(txn.transacted_at, tz=UTC).date()
    row.description = txn.description or ""
    row.amount = txn.amount / CENTS  # integer cents → dollars; negative = money out
    row.status = txn.status  # 'pending' | 'posted'
    row.category = None  # enrichment is a follow-up
    row.details = None
    row.synced_at = now


def sync_balance(db: Session, account_id: str) -> None:
    """Refresh our balance row from the account's latest balance object."""
    if _syncable_account(db, account_id, "refreshed_balance") is None:
        return
    fc = stripe_client().v1.financial_connections.accounts.retrieve(account_id)
    balance = getattr(fc, "balance", None)
    if balance is None:
        return

    cash = getattr(balance, "cash", None)
    available_cents = usd_minor_units(getattr(cash, "available", None)) if cash else None
    ledger_cents = usd_minor_units(getattr(balance, "current", None))

    row = db.get(Balance, account_id)
    if row is None:
        row = Balance(account_id=account_id)
        db.add(row)
    row.available = available_cents / CENTS if available_cents is not None else None
    row.ledger = ledger_cents / CENTS if ledger_cents is not None else None
    row.updated_at = datetime.now(UTC)
    db.commit()


def set_connection_state(
    db: Session,
    account_id: str,
    state: Literal["deactivated", "disconnected", "reactivated"],
) -> None:
    """Apply provider health without confusing inactivity with user intent.

    Stripe ``deactivated`` means the authorization needs attention and may be
    relinked. ``disconnected`` is terminal. Only the latter may move the app
    enrollment into its Disconnected section.
    """
    account = db.get(Account, account_id)
    if account is None:
        return
    enrollment = db.get(Enrollment, account.enrollment_id)
    if enrollment is None:
        return

    if state == "deactivated":
        account.status = "inactive"
    elif state == "reactivated":
        account.status = "active"
    else:
        account.status = "disconnected"
        db.flush()
        sibling_statuses = db.execute(
            select(Account.status).where(Account.enrollment_id == enrollment.id)
        ).scalars()
        if all(status == "disconnected" for status in sibling_statuses):
            enrollment.disconnected_at = datetime.now(UTC)
    db.commit()
