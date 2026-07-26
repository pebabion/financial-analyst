"""Conservative, auditable repair of duplicate logical bank accounts."""

import re
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.banking import Account, Balance, Enrollment, ProviderAccount, Transaction

_DATE_TOLERANCE_DAYS = 2
_SUPERSESSION_REASON = "provider_metadata_drift"


def _normalized_name(value: str) -> str:
    words = "".join(character if character.isalnum() else " " for character in value.casefold())
    return " ".join(words.split())


def _normalized_description(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


@dataclass(frozen=True)
class DuplicateCandidate:
    canonical_account_id: str
    duplicate_account_id: str
    enrollment_id: str
    institution_name: str
    masked_account: str


@dataclass(frozen=True)
class MergeReport:
    canonical_account_id: str
    duplicate_account_id: str
    current_provider_account_id: str
    provider_links_moved: int
    transactions_moved: int
    duplicate_transactions_removed: int
    balance_moved: bool
    applied: bool

    def to_dict(self) -> dict:
        return asdict(self)


def find_duplicate_candidates(
    db: Session,
    *,
    user_id: str | None = None,
    enrollment_id: str | None = None,
) -> list[DuplicateCandidate]:
    """List only high-confidence pairs; an operator still chooses the winner."""
    query = (
        select(Account, Enrollment)
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .where(
            Account.superseded_by_account_id.is_(None),
            Account.last_four != "",
        )
    )
    if user_id is not None:
        query = query.where(Enrollment.user_id == user_id)
    if enrollment_id is not None:
        query = query.where(Enrollment.id == enrollment_id)
    rows = list(db.execute(query).all())

    current_account_ids = set(
        db.execute(select(ProviderAccount.account_id).where(ProviderAccount.is_current.is_(True)))
        .scalars()
        .all()
    )
    groups: dict[tuple[str, str, str], list[tuple[Account, Enrollment]]] = {}
    for account, enrollment in rows:
        key = (account.enrollment_id, account.type.casefold(), account.last_four)
        groups.setdefault(key, []).append((account, enrollment))

    candidates: list[DuplicateCandidate] = []
    for group in groups.values():
        for (first, enrollment), (second, _) in combinations(group, 2):
            if _normalized_name(first.name) != _normalized_name(second.name):
                continue
            first_current = first.id in current_account_ids
            second_current = second.id in current_account_ids
            if first_current == second_current:
                continue
            canonical, duplicate = (second, first) if first_current else (first, second)
            candidates.append(
                DuplicateCandidate(
                    canonical_account_id=canonical.id,
                    duplicate_account_id=duplicate.id,
                    enrollment_id=enrollment.id,
                    institution_name=enrollment.institution_name,
                    masked_account=f"{canonical.name} ····{canonical.last_four}",
                )
            )
    return sorted(candidates, key=lambda row: (row.institution_name, row.masked_account))


def _duplicate_transaction_ids(
    transactions: list[Transaction],
    current_provider_account_id: str,
) -> set[str]:
    current = [
        transaction
        for transaction in transactions
        if transaction.provider_account_id == current_provider_account_id
    ]
    buckets: dict[tuple[Decimal, str], list[tuple[date, str]]] = {}
    for transaction in current:
        key = Decimal(transaction.amount), _normalized_description(transaction.description)
        buckets.setdefault(key, []).append((transaction.date, transaction.id))
    for candidates in buckets.values():
        candidates.sort()

    old = sorted(
        (
            transaction
            for transaction in transactions
            if transaction.provider_account_id != current_provider_account_id
        ),
        key=lambda transaction: (transaction.date, transaction.id),
    )
    used_current_ids: set[str] = set()
    duplicate_ids: set[str] = set()
    for transaction in old:
        key = Decimal(transaction.amount), _normalized_description(transaction.description)
        candidates = [
            candidate
            for candidate in buckets.get(key, [])
            if candidate[1] not in used_current_ids
            and abs((candidate[0] - transaction.date).days) <= _DATE_TOLERANCE_DAYS
        ]
        if not candidates:
            continue
        _, matched_id = min(
            candidates,
            key=lambda candidate: (
                abs((candidate[0] - transaction.date).days),
                candidate[1],
            ),
        )
        used_current_ids.add(matched_id)
        duplicate_ids.add(transaction.id)
    return duplicate_ids


def merge_duplicate_accounts(
    db: Session,
    *,
    canonical_account_id: str,
    duplicate_account_id: str,
    apply: bool = False,
) -> MergeReport:
    """Merge a proven duplicate into the original account, or preview it."""
    if canonical_account_id == duplicate_account_id:
        raise ValueError("Canonical and duplicate account must be different")

    query = select(Account).where(Account.id.in_([canonical_account_id, duplicate_account_id]))
    if apply:
        query = query.with_for_update()
    accounts = {account.id: account for account in db.execute(query).scalars().all()}
    canonical = accounts.get(canonical_account_id)
    duplicate = accounts.get(duplicate_account_id)
    if canonical is None or duplicate is None:
        raise ValueError("Both account ids must exist")
    if canonical.superseded_by_account_id or duplicate.superseded_by_account_id:
        raise ValueError("Neither account may already be superseded")
    if canonical.enrollment_id != duplicate.enrollment_id:
        raise ValueError("Accounts belong to different connections")
    if canonical.type.casefold() != duplicate.type.casefold():
        raise ValueError("Account categories do not match")
    if not canonical.last_four or canonical.last_four != duplicate.last_four:
        raise ValueError("A matching non-empty last four is required")
    if _normalized_name(canonical.name) != _normalized_name(duplicate.name):
        raise ValueError("Account names are too different to merge safely")

    link_query = select(ProviderAccount).where(
        ProviderAccount.account_id.in_([canonical.id, duplicate.id])
    )
    if apply:
        link_query = link_query.with_for_update()
    links = list(db.execute(link_query).scalars().all())
    current_links = [link for link in links if link.is_current]
    if len(current_links) != 1:
        raise ValueError("Exactly one current provider account is required")
    current_link = current_links[0]
    live_account = canonical if current_link.account_id == canonical.id else duplicate

    transactions = list(
        db.execute(
            select(Transaction).where(Transaction.account_id.in_([canonical.id, duplicate.id]))
        )
        .scalars()
        .all()
    )
    duplicate_transaction_ids = _duplicate_transaction_ids(transactions, current_link.id)
    duplicate_balance = db.get(Balance, duplicate.id)
    canonical_balance = db.get(Balance, canonical.id)
    balance_moved = bool(
        duplicate_balance is not None
        and (
            canonical_balance is None or duplicate_balance.updated_at > canonical_balance.updated_at
        )
    )
    report = MergeReport(
        canonical_account_id=canonical.id,
        duplicate_account_id=duplicate.id,
        current_provider_account_id=current_link.id,
        provider_links_moved=sum(link.account_id == duplicate.id for link in links),
        transactions_moved=sum(
            transaction.account_id == duplicate.id
            and transaction.id not in duplicate_transaction_ids
            for transaction in transactions
        ),
        duplicate_transactions_removed=len(duplicate_transaction_ids),
        balance_moved=balance_moved,
        applied=apply,
    )
    if not apply:
        return report

    for field in (
        "institution_id",
        "institution_name",
        "name",
        "type",
        "subtype",
        "currency",
        "last_four",
        "status",
        "synced_at",
    ):
        setattr(canonical, field, getattr(live_account, field))
    refresh_times = [
        value
        for value in (
            canonical.balance_refresh_requested_at,
            duplicate.balance_refresh_requested_at,
        )
        if value is not None
    ]
    canonical.balance_refresh_requested_at = max(refresh_times) if refresh_times else None

    for transaction in transactions:
        if transaction.id in duplicate_transaction_ids:
            db.delete(transaction)
        else:
            transaction.account_id = canonical.id
    for link in links:
        link.account_id = canonical.id

    if balance_moved:
        if canonical_balance is None:
            canonical_balance = Balance(account_id=canonical.id)
            db.add(canonical_balance)
        canonical_balance.available = duplicate_balance.available
        canonical_balance.ledger = duplicate_balance.ledger
        canonical_balance.updated_at = duplicate_balance.updated_at
    if duplicate_balance is not None:
        db.delete(duplicate_balance)

    duplicate.status = "disconnected"
    duplicate.balance_refresh_requested_at = None
    duplicate.superseded_by_account_id = canonical.id
    duplicate.superseded_at = datetime.now(UTC)
    duplicate.supersession_reason = _SUPERSESSION_REASON
    db.commit()
    return report
