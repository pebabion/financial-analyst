"""Sync Teller API data to local database."""

import logging
from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.teller import TellerCertificateError, get_teller_client
from app.models.teller import Account, Balance, Enrollment, Transaction

logger = logging.getLogger(__name__)

MAX_TXN_PER_PAGE = 500


def sync_all() -> None:
    """Fetch all accounts, balances, and transactions from Teller for all active enrollments."""
    logger.info("Starting Teller sync")

    with SessionLocal() as db:
        enrollments = db.query(Enrollment).filter(Enrollment.disconnected_at.is_(None)).all()
        logger.info("Found %d active enrollments", len(enrollments))

        for enrollment in enrollments:
            try:
                _sync_enrollment(db, enrollment)
            except TellerCertificateError as e:
                db.rollback()
                logger.warning("Skipping enrollment %s: %s", enrollment.id, e)
            except Exception:
                # Isolate failures so one bad enrollment can't abort the batch.
                db.rollback()
                logger.exception(
                    "Failed to sync enrollment %s (%s)",
                    enrollment.id,
                    enrollment.institution_name,
                )

    logger.info("Teller sync complete")


def _sync_enrollment(db: Session, enrollment: Enrollment) -> None:
    """Sync all data for a single enrollment."""
    logger.info("Syncing enrollment %s (%s)", enrollment.id, enrollment.institution_name)
    now = datetime.now(UTC)

    with get_teller_client(enrollment.access_token, enrollment.environment) as client:
        # 1. Sync accounts
        resp = client.get("/accounts")
        resp.raise_for_status()
        accounts = resp.json()
        logger.info("Fetched %d accounts", len(accounts))

        for acc in accounts:
            _upsert_account(db, acc, now)

        # 2. Sync balances and transactions per account
        for acc in accounts:
            account_id = acc["id"]

            resp = client.get(f"/accounts/{account_id}/balances")
            if resp.status_code == 200:
                _upsert_balance(db, resp.json(), now)

            _sync_transactions(client, db, account_id, now)

        db.commit()


def _upsert_account(db: Session, data: dict, now: datetime) -> None:
    values = {
        "id": data["id"],
        "enrollment_id": data["enrollment_id"],
        "institution_id": data["institution"]["id"],
        "institution_name": data["institution"]["name"],
        "name": data["name"],
        "type": data["type"],
        "subtype": data["subtype"],
        "currency": data["currency"],
        "last_four": data["last_four"],
        "status": data["status"],
        "synced_at": now,
    }
    stmt = (
        insert(Account)
        .values(values)
        .on_conflict_do_update(
            index_elements=["id"],
            set_={k: v for k, v in values.items() if k != "id"},
        )
    )
    db.execute(stmt)


def _upsert_balance(db: Session, data: dict, now: datetime) -> None:
    values = {
        "account_id": data["account_id"],
        "available": data.get("available"),
        "ledger": data.get("ledger"),
        "updated_at": now,
    }
    stmt = (
        insert(Balance)
        .values(values)
        .on_conflict_do_update(
            index_elements=["account_id"],
            set_={k: v for k, v in values.items() if k != "account_id"},
        )
    )
    db.execute(stmt)


def _sync_transactions(client, db: Session, account_id: str, now: datetime) -> None:
    """Fetch all transactions for an account, paginating with from_id."""
    total = 0
    from_id = None

    while True:
        params: dict[str, str | int] = {"count": MAX_TXN_PER_PAGE}
        if from_id:
            params["from_id"] = from_id

        resp = client.get(f"/accounts/{account_id}/transactions", params=params)
        if resp.status_code != 200:
            logger.warning("Failed to fetch transactions for %s: %s", account_id, resp.status_code)
            break

        txns = resp.json()
        if not txns:
            break

        for txn in txns:
            _upsert_transaction(db, txn, now)

        total += len(txns)

        if len(txns) < MAX_TXN_PER_PAGE:
            break

        from_id = txns[-1]["id"]

    logger.info("Synced %d transactions for account %s", total, account_id)


def _upsert_transaction(db: Session, data: dict, now: datetime) -> None:
    values = {
        "id": data["id"],
        "account_id": data["account_id"],
        "date": data["date"],
        "description": data["description"],
        "amount": data["amount"],
        "status": data["status"],
        "type": data["type"],
        "category": data.get("category"),
        "details": data.get("details"),
        "synced_at": now,
    }
    stmt = (
        insert(Transaction)
        .values(values)
        .on_conflict_do_update(
            index_elements=["id"],
            set_={k: v for k, v in values.items() if k != "id"},
        )
    )
    db.execute(stmt)
