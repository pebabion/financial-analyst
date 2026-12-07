"""Pull transactions from Plaid with /transactions/sync and store them.

Plaid's webhook says *that* an Item has new data; this fetches *what*
changed since the cursor saved on the Item, and saves the new cursor in the
same commit as the rows, so a crash replays a page rather than skipping one.

Rows follow the app's conventions (see ``plaid_accounts``):

* ``amount`` is signed with money *in* positive. Plaid reports money *out*
  as positive, so every amount is negated. The agent's spending maths and
  the dashboard depend on this sign.
* ``status`` is ``posted`` or ``pending``. When a pending transaction posts,
  Plaid sends the posted one under a new id and lists the pending id in
  ``removed``, so the pending row is deleted rather than updated.
* ``category`` and ``details`` stay NULL: the agent prompt says they are
  reserved for later enrichment, and the drift locks hold it to that.

One sync runs per Item at a time: the Item row is locked for the whole run,
and a second caller (webhook racing the worker) skips instead of waiting.
"""

import logging
from dataclasses import dataclass, field
from decimal import Decimal

from plaid import ApiException
from plaid.model.transactions_sync_request import TransactionsSyncRequest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.clock import naive_utcnow
from app.core.database import SessionLocal
from app.core.plaid import decrypt_access_token, plaid_client
from app.models.banking import Account, Enrollment, PlaidItem, ProviderAccount, Transaction
from app.services.plaid_accounts import upsert_item_accounts
from app.services.plaid_link import plaid_error_code

logger = logging.getLogger(__name__)

# Plaid's page limit.
PAGE_SIZE = 500
# Data changed between pages: Plaid says to restart from the first cursor.
_MUTATION_DURING_PAGINATION = "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION"
_PAGINATION_ATTEMPTS = 3
# Errors that only the user can fix, by signing in again through Link. Until
# then the connection shows "needs attention" and syncs stop working.
NEEDS_USER_CODES = frozenset(
    {
        "ITEM_LOGIN_REQUIRED",
        "PENDING_EXPIRATION",
        "PENDING_DISCONNECT",
        "ACCESS_NOT_GRANTED",
        "NO_ACCOUNTS",
        "USER_PERMISSION_REVOKED",
        "USER_ACCOUNT_REVOKED",
        "ITEM_NOT_FOUND",
    }
)


@dataclass
class SyncResult:
    added: int = 0
    modified: int = 0
    removed: int = 0
    skipped: str | None = None


@dataclass
class _Changes:
    cursor: str | None
    accounts: list = field(default_factory=list)
    added: list = field(default_factory=list)
    modified: list = field(default_factory=list)
    removed: list = field(default_factory=list)


def _set_link_status(db: Session, item: PlaidItem, status: str) -> None:
    """Set the Item's current, still-connected provider links to ``status``."""
    links = db.execute(
        select(ProviderAccount)
        .join(Account, ProviderAccount.account_id == Account.id)
        .where(
            Account.enrollment_id == item.enrollment_id,
            ProviderAccount.is_current.is_(True),
            ProviderAccount.status != "disconnected",
        )
    ).scalars()
    for link in links:
        link.status = status


def mark_item_needs_user(db: Session, item: PlaidItem, code: str) -> None:
    """The bank wants the user to sign in again. Caller commits."""
    item.error_code = code
    _set_link_status(db, item, "inactive")


def mark_item_healthy(db: Session, item: PlaidItem) -> None:
    """Clear a stored error after the Item works again. Caller commits."""
    item.error_code = None
    _set_link_status(db, item, "active")


def _fetch_changes(client, access_token: str, cursor: str | None) -> _Changes:
    for attempt in range(_PAGINATION_ATTEMPTS):
        changes = _Changes(cursor=cursor)
        try:
            while True:
                request = {"access_token": access_token, "count": PAGE_SIZE}
                if changes.cursor:
                    request["cursor"] = changes.cursor
                page = client.transactions_sync(TransactionsSyncRequest(**request))
                changes.added.extend(page.added)
                changes.modified.extend(page.modified)
                changes.removed.extend(page.removed)
                if page.accounts:
                    changes.accounts = list(page.accounts)
                changes.cursor = page.next_cursor
                if not page.has_more:
                    return changes
        except ApiException as exc:
            last = attempt == _PAGINATION_ATTEMPTS - 1
            if plaid_error_code(exc) != _MUTATION_DURING_PAGINATION or last:
                raise
            logger.info("Plaid data changed during pagination; restarting sync")
    raise AssertionError("unreachable")


def _amount(value: object) -> Decimal:
    # Through str so 12.1 stays 12.1; negated to money-in-positive.
    return -Decimal(str(value))


def _store(db: Session, changes: _Changes, now) -> tuple[int, int, int]:
    provider_ids = {str(t.account_id) for t in changes.added + changes.modified}
    links = {
        link.id: link
        for link in db.execute(
            select(ProviderAccount).where(ProviderAccount.id.in_(provider_ids))
        ).scalars()
    }
    stored = {"added": 0, "modified": 0}
    for kind, transactions in (("added", changes.added), ("modified", changes.modified)):
        for txn in transactions:
            link = links.get(str(txn.account_id))
            if link is None:
                logger.warning("Plaid transaction for unknown account; skipped")
                continue
            row = db.get(Transaction, str(txn.transaction_id))
            if row is None:
                row = Transaction(id=str(txn.transaction_id))
                db.add(row)
            row.account_id = link.account_id
            row.provider_account_id = link.id
            row.date = txn.date
            row.description = txn.name or getattr(txn, "merchant_name", None) or "Transaction"
            row.amount = _amount(txn.amount)
            row.status = "pending" if txn.pending else "posted"
            row.category = None
            row.details = None
            row.synced_at = now
            stored[kind] += 1

    removed_ids = [str(r.transaction_id) for r in changes.removed]
    removed = 0
    if removed_ids:
        removed = db.execute(delete(Transaction).where(Transaction.id.in_(removed_ids))).rowcount
    return stored["added"], stored["modified"], removed


def sync_item(db: Session, item_id: str) -> SyncResult:
    """Fetch and store everything new for one Item. Commits."""
    item = db.execute(
        select(PlaidItem).where(PlaidItem.id == item_id).with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if item is None:
        db.rollback()
        return SyncResult(skipped="busy_or_unknown")
    enrollment = db.get(Enrollment, item.enrollment_id)
    if item.removed_at is not None or enrollment is None or enrollment.disconnected_at:
        db.rollback()
        return SyncResult(skipped="disconnected")

    try:
        changes = _fetch_changes(
            plaid_client(item.environment),
            decrypt_access_token(item.access_token_ciphertext),
            item.transactions_cursor,
        )
    except ApiException as exc:
        code = plaid_error_code(exc)
        logger.warning("Plaid sync failed for item %s: %s", item.id, code or exc.status)
        if code in NEEDS_USER_CODES:
            mark_item_needs_user(db, item, code)
            db.commit()
        else:
            db.rollback()
        return SyncResult(skipped=code or "error")

    now = naive_utcnow()
    if changes.accounts:
        upsert_item_accounts(db, enrollment, changes.accounts, now=now)
    added, modified, removed = _store(db, changes, now)
    item.transactions_cursor = changes.cursor
    mark_item_healthy(db, item)
    db.commit()
    logger.info(
        "Plaid sync for item %s: %d added, %d modified, %d removed",
        item.id,
        added,
        modified,
        removed,
    )
    return SyncResult(added=added, modified=modified, removed=removed)


def sync_item_in_background(item_id: str) -> None:
    """Entry point for background tasks: own session, never raises."""
    with SessionLocal() as db:
        try:
            sync_item(db, item_id)
        except Exception:
            db.rollback()
            logger.exception("Plaid sync crashed for item %s", item_id)


def sync_all_items(db: Session) -> int:
    """Sync every live Item. A safety net for missed webhooks; the worker runs it."""
    item_ids = (
        db.execute(
            select(PlaidItem.id)
            .join(Enrollment, PlaidItem.enrollment_id == Enrollment.id)
            .where(PlaidItem.removed_at.is_(None), Enrollment.disconnected_at.is_(None))
        )
        .scalars()
        .all()
    )
    db.rollback()
    synced = 0
    for item_id in item_ids:
        try:
            if sync_item(db, item_id).skipped is None:
                synced += 1
        except Exception:
            db.rollback()
            logger.exception("Plaid sync crashed for item %s", item_id)
    return synced
