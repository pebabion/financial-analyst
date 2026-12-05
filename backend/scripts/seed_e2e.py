"""Seed the E2E database with bank data for the Playwright data spec
(frontend/e2e/data.spec.ts — keep the names in sync).

Rows are shaped like real sync output: amounts in dollars, money out
negative, enrichment fields (category, details) NULL. The 2026-07
serialization 500 came from hand-shaped fixtures that prod rows did not
match. Stripe's sync is gone and Plaid's is not built yet; once it is, write
transactions through its upsert again instead of constructing rows here.

Requires: DATABASE_URL, CLERK_SECRET_KEY, E2E_CLERK_USER_EMAIL (the user id
is resolved via Clerk so the browser session and the seed agree).
"""

import os
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clerk_backend_api import Clerk
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.banking import Account, Balance, Enrollment, ProviderAccount, Transaction
from app.models.user import User

ENROLLMENT_ID = "enr_e2e_seed"
ACCOUNT_ID = "acc_e2e_checking"
PROVIDER_ACCOUNT_ID = "prov_e2e_checking"

TRANSACTIONS = [
    {
        "id": "txn_e2e_1",
        "amount": Decimal("-12.50"),
        "description": "ROCKET RIDES E2E",
        "status": "posted",
    },
    {
        "id": "txn_e2e_2",
        "amount": Decimal("2500.00"),
        "description": "PAYROLL E2E",
        "status": "posted",
    },
    {
        "id": "txn_e2e_3",
        "amount": Decimal("-4.50"),
        "description": "COFFEE E2E",
        "status": "pending",
    },
]


def resolve_user_id(email: str) -> str:
    clerk = Clerk(bearer_auth=os.environ["CLERK_SECRET_KEY"])
    users = clerk.users.list(request={"email_address": [email]})
    if not users:
        raise SystemExit(f"no Clerk user for {email}")
    return users[0].id


def seed(db: Session, user_id: str, email: str) -> None:
    now = datetime.now(UTC)

    # Idempotent: wipe this script's rows, then rebuild.
    db.query(Transaction).filter(Transaction.account_id == ACCOUNT_ID).delete()
    db.query(Balance).filter(Balance.account_id == ACCOUNT_ID).delete()
    db.query(ProviderAccount).filter(ProviderAccount.account_id == ACCOUNT_ID).delete()
    db.query(Account).filter(Account.id == ACCOUNT_ID).delete()
    db.query(Enrollment).filter(Enrollment.id == ENROLLMENT_ID).delete()
    if db.get(User, user_id) is None:
        db.add(User(id=user_id, email=email, name="E2E User"))

    db.add(
        Enrollment(
            id=ENROLLMENT_ID,
            user_id=user_id,
            institution_id="e2e_bank",
            institution_name="E2E Bank",
        )
    )
    db.flush()
    account = Account(
        id=ACCOUNT_ID,
        enrollment_id=ENROLLMENT_ID,
        institution_id="e2e_bank",
        institution_name="E2E Bank",
        name="E2E Checking",
        type="cash",
        subtype="checking",
        currency="USD",
        last_four="4242",
        status="active",
        synced_at=now,
    )
    db.add(account)
    db.flush()
    provider_account = ProviderAccount(
        id=PROVIDER_ACCOUNT_ID,
        account_id=ACCOUNT_ID,
        status="active",
        is_current=True,
    )
    db.add(provider_account)
    db.flush()
    for i, payload in enumerate(TRANSACTIONS):
        db.add(
            Transaction(
                **payload,
                account_id=ACCOUNT_ID,
                provider_account_id=PROVIDER_ACCOUNT_ID,
                date=(now - timedelta(days=i)).date(),
                category=None,
                details=None,
                synced_at=now,
            )
        )

    db.add(Balance(account_id=ACCOUNT_ID, available=1234.56, ledger=1200.00, updated_at=now))
    db.commit()


def main() -> None:
    email = os.environ["E2E_CLERK_USER_EMAIL"]
    user_id = resolve_user_id(email)
    engine = create_engine(os.environ["DATABASE_URL"])
    with Session(engine) as db:
        seed(db, user_id, email)
    print(f"seeded {ACCOUNT_ID} ({len(TRANSACTIONS)} transactions) for {user_id}")


if __name__ == "__main__":
    main()
