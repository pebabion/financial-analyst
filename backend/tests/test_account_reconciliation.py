"""Durable repair of duplicates created by provider metadata drift."""

from datetime import UTC, date, datetime, timedelta

from app.models.banking import Balance, ProviderAccount, Transaction
from app.services.account_reconciliation import (
    find_duplicate_candidates,
    merge_duplicate_accounts,
)
from tests.conftest import TEST_USER_ID


def _seed_amex_duplicate(db, user_factory, enrollment_factory, account_factory):
    user_factory(TEST_USER_ID)
    enrollment = enrollment_factory(
        institution_id="amex",
        institution_name="American Express",
    )
    canonical = account_factory(
        enrollment,
        id="acc_original",
        name="Platinum Card",
        type="credit",
        subtype="credit_card",
        last_four="2004",
        status="disconnected",
        with_balance=True,
        with_transaction=True,
    )
    duplicate = account_factory(
        enrollment,
        id="acc_duplicate",
        name="Platinum Card®",
        type="credit",
        subtype="line_of_credit",
        last_four="2004",
        status="active",
        with_balance=True,
        with_transaction=True,
    )
    old_link = db.get(ProviderAccount, canonical.id)
    old_link.is_current = False
    old_link.status = "disconnected"
    canonical_balance = db.get(Balance, canonical.id)
    duplicate_balance = db.get(Balance, duplicate.id)
    canonical_balance.updated_at = datetime.now(UTC) - timedelta(days=2)
    duplicate_balance.available = 2000
    duplicate_balance.ledger = 2100
    duplicate_balance.updated_at = datetime.now(UTC)
    duplicate_transaction = db.get(Transaction, f"txn_{duplicate.id}")
    duplicate_transaction.date = date(2026, 3, 2)
    db.add(
        Transaction(
            id="txn_old_unique",
            account_id=canonical.id,
            provider_account_id=old_link.id,
            date=date(2025, 1, 1),
            description="OLD HISTORY",
            amount=-99,
            status="posted",
            category=None,
            details=None,
            synced_at=datetime.now(UTC),
        )
    )
    db.commit()
    return enrollment, canonical, duplicate


def test_candidate_and_dry_run_do_not_mutate(db, user_factory, enrollment_factory, account_factory):
    enrollment, canonical, duplicate = _seed_amex_duplicate(
        db, user_factory, enrollment_factory, account_factory
    )

    candidates = find_duplicate_candidates(db, user_id=TEST_USER_ID)
    assert len(candidates) == 1
    assert candidates[0].canonical_account_id == canonical.id
    assert candidates[0].duplicate_account_id == duplicate.id
    assert candidates[0].enrollment_id == enrollment.id

    report = merge_duplicate_accounts(
        db,
        canonical_account_id=canonical.id,
        duplicate_account_id=duplicate.id,
    )

    assert report.applied is False
    assert report.provider_links_moved == 1
    assert report.duplicate_transactions_removed == 1
    assert report.balance_moved is True
    db.refresh(duplicate)
    assert duplicate.superseded_by_account_id is None
    assert db.get(Transaction, f"txn_{canonical.id}") is not None


def test_apply_preserves_history_and_hides_auditable_tombstone(
    client, db, user_factory, enrollment_factory, account_factory
):
    _, canonical, duplicate = _seed_amex_duplicate(
        db, user_factory, enrollment_factory, account_factory
    )

    report = merge_duplicate_accounts(
        db,
        canonical_account_id=canonical.id,
        duplicate_account_id=duplicate.id,
        apply=True,
    )

    assert report.applied is True
    db.refresh(canonical)
    db.refresh(duplicate)
    assert canonical.name == "Platinum Card®"
    assert canonical.subtype == "line_of_credit"
    assert duplicate.superseded_by_account_id == canonical.id
    assert duplicate.superseded_at is not None
    assert duplicate.supersession_reason == "provider_metadata_drift"
    assert db.get(Balance, duplicate.id) is None
    assert float(db.get(Balance, canonical.id).ledger) == 2100
    assert db.get(Transaction, f"txn_{canonical.id}") is None
    assert db.get(Transaction, f"txn_{duplicate.id}").account_id == canonical.id
    assert db.get(Transaction, "txn_old_unique").account_id == canonical.id
    assert {link.account_id for link in db.query(ProviderAccount).all()} == {canonical.id}

    listed = client.get("/api/banking/accounts")
    assert listed.status_code == 200
    assert [account["id"] for account in listed.json()] == [canonical.id]
    assert client.get(f"/api/banking/accounts/{duplicate.id}/transactions").status_code == 404
