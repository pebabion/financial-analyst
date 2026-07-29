"""Webhook-driven Stripe sync through replaceable provider account links."""

import logging
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.stripe_fc import stripe_client, stripe_relink_client, usd_minor_units
from app.models.banking import Account, Balance, Enrollment, ProviderAccount, Transaction

logger = logging.getLogger(__name__)

CENTS = 100
_PAGE = 100
_DATE_TOLERANCE_DAYS = 2


@dataclass(frozen=True)
class _ProviderContext:
    link: ProviderAccount
    account: Account
    enrollment: Enrollment


def _provider_context(
    db: Session,
    provider_account_id: str,
    event: str,
    *,
    require_syncable: bool = True,
) -> _ProviderContext | None:
    # Serialize webhook writes with the duplicate-repair transaction, which
    # moves provider links and their data as one atomic operation.
    link = db.execute(
        select(ProviderAccount).where(ProviderAccount.id == provider_account_id).with_for_update()
    ).scalar_one_or_none()
    if link is None:
        logger.warning("%s for unknown provider account %s", event, provider_account_id)
        return None
    account = db.get(Account, link.account_id)
    enrollment = db.get(Enrollment, account.enrollment_id) if account else None
    if account is None or enrollment is None:
        logger.warning("%s has a broken provider-account mapping: %s", event, provider_account_id)
        return None
    if require_syncable and not link.is_current:
        logger.info("%s ignored for superseded provider account %s", event, provider_account_id)
        return None
    if require_syncable and enrollment.disconnected_at is not None:
        logger.info("%s ignored: enrollment disconnected for %s", event, provider_account_id)
        return None
    return _ProviderContext(link=link, account=account, enrollment=enrollment)


def sync_transactions(db: Session, provider_account_id: str) -> int:
    """Upsert a provider snapshot into its stable logical account."""
    context = _provider_context(db, provider_account_id, "refreshed_transactions")
    if context is None:
        return 0

    client = stripe_client()
    synced = 0
    now = datetime.now(UTC)
    starting_after: str | None = None
    provider_transactions: list[object] = []
    while True:
        params: dict = {"account": provider_account_id, "limit": _PAGE}
        if starting_after:
            params["starting_after"] = starting_after
        page = client.v1.financial_connections.transactions.list(params=params)
        provider_transactions.extend(page.data)
        for txn in page.data:
            _upsert_transaction(db, context, txn, now)
            synced += 1
        if not page.has_more or not page.data:
            break
        starting_after = page.data[-1].id

    db.flush()
    _remove_superseded_duplicates(db, context, provider_transactions)
    context.account.synced_at = now
    db.commit()
    return synced


def _upsert_transaction(
    db: Session,
    context: _ProviderContext,
    txn: object,
    now: datetime,
) -> None:
    row = db.get(Transaction, txn.id)
    if txn.status == "void":
        if row is not None:
            db.delete(row)
        return
    if row is None:
        row = Transaction(
            id=txn.id,
            account_id=context.account.id,
            provider_account_id=context.link.id,
        )
        db.add(row)
    row.account_id = context.account.id
    row.provider_account_id = context.link.id
    row.date = datetime.fromtimestamp(txn.transacted_at, tz=UTC).date()
    row.description = txn.description or ""
    row.amount = txn.amount / CENTS
    row.status = txn.status
    row.category = None
    row.details = None
    row.synced_at = now


def _normalized_description(value: object | None) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).casefold()


def _provider_transaction_key(txn: object) -> tuple[Decimal, str]:
    return Decimal(txn.amount) / CENTS, _normalized_description(txn.description)


def _provider_transaction_date(txn: object) -> date:
    return datetime.fromtimestamp(txn.transacted_at, tz=UTC).date()


def _remove_superseded_duplicates(
    db: Session,
    context: _ProviderContext,
    provider_transactions: list[object],
) -> int:
    """Remove old-provider copies while preserving genuinely unique history.

    Stripe changes transaction ids across reauthentication and can shift a
    posted date by a day. Match one-to-one by amount, normalized description,
    and a small date tolerance. Unmatched old rows remain attached to the
    stable logical account, so reconnecting never erases history.
    """
    current = [txn for txn in provider_transactions if txn.status != "void"]
    buckets: dict[tuple[Decimal, str], list[tuple[date, str]]] = {}
    for txn in current:
        buckets.setdefault(_provider_transaction_key(txn), []).append(
            (_provider_transaction_date(txn), txn.id)
        )
    for candidates in buckets.values():
        candidates.sort()

    old_rows = list(
        db.execute(
            select(Transaction)
            .where(
                Transaction.account_id == context.account.id,
                Transaction.provider_account_id != context.link.id,
            )
            .order_by(Transaction.date, Transaction.id)
        )
        .scalars()
        .all()
    )
    used_ids: set[str] = set()
    removed = 0
    for old in old_rows:
        key = Decimal(old.amount), _normalized_description(old.description)
        candidates = [
            (candidate_date, candidate_id)
            for candidate_date, candidate_id in buckets.get(key, [])
            if candidate_id not in used_ids
            and abs((candidate_date - old.date).days) <= _DATE_TOLERANCE_DAYS
        ]
        if not candidates:
            continue
        _, matched_id = min(
            candidates,
            key=lambda candidate: (abs((candidate[0] - old.date).days), candidate[1]),
        )
        used_ids.add(matched_id)
        db.delete(old)
        removed += 1
    if removed:
        logger.info(
            "Removed %d superseded transaction copies for logical account %s",
            removed,
            context.account.id,
        )
    return removed


def sync_balance(db: Session, provider_account_id: str) -> None:
    context = _provider_context(db, provider_account_id, "refreshed_balance")
    if context is None:
        return
    fc = stripe_client().v1.financial_connections.accounts.retrieve(provider_account_id)
    balance = getattr(fc, "balance", None)
    if balance is None:
        return

    cash = getattr(balance, "cash", None)
    available_cents = usd_minor_units(getattr(cash, "available", None)) if cash else None
    ledger_cents = usd_minor_units(getattr(balance, "current", None))

    row = db.get(Balance, context.account.id)
    if row is None:
        row = Balance(account_id=context.account.id)
        db.add(row)
    row.available = available_cents / CENTS if available_cents is not None else None
    row.ledger = ledger_cents / CENTS if ledger_cents is not None else None
    row.updated_at = datetime.now(UTC)
    db.commit()


def _capture_authorization(context: _ProviderContext) -> None:
    try:
        provider_account = stripe_relink_client().v1.financial_connections.accounts.retrieve(
            context.link.id
        )
        authorization = getattr(provider_account, "authorization", None)
        if isinstance(authorization, str) and authorization:
            context.enrollment.provider_authorization_id = authorization
    except Exception:
        logger.warning(
            "Could not capture relink authorization for %s",
            context.link.id,
            exc_info=True,
        )


def set_connection_state(
    db: Session,
    provider_account_id: str,
    state: Literal["deactivated", "disconnected", "reactivated"],
) -> None:
    """Update provider health; only current links affect the logical account."""
    context = _provider_context(
        db,
        provider_account_id,
        state,
        require_syncable=False,
    )
    if context is None:
        return

    context.link.status = {
        "deactivated": "inactive",
        "reactivated": "active",
        "disconnected": "disconnected",
    }[state]
    if not context.link.is_current:
        db.commit()
        return

    context.account.status = context.link.status
    if state == "deactivated":
        _capture_authorization(context)
    elif state == "disconnected":
        db.flush()
        sibling_statuses = list(
            db.execute(
                select(ProviderAccount.status)
                .join(Account, ProviderAccount.account_id == Account.id)
                .where(
                    Account.enrollment_id == context.enrollment.id,
                    ProviderAccount.is_current.is_(True),
                )
            ).scalars()
        )
        if sibling_statuses and all(status == "disconnected" for status in sibling_statuses):
            context.enrollment.disconnected_at = datetime.now(UTC)
    db.commit()
