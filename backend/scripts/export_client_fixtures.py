"""Export JSON fixtures from the backend's pydantic response schemas for the
client drift-locks: FinancierKit's Swift models must decode every file this
script writes (ios/FinancierKit/Tests/FinancierKitTests/FixtureTests), and
the web frontend's TypeScript types must accept them via `satisfies` checks
(frontend/src/types/contract.test.ts) enforced by `tsc --noEmit`.

Run via `just client-fixtures` after changing anything in app/schemas/ —
a field rename that would break a client fails in CI (the `ios` job diffs
both output directories) instead of on someone's phone or browser.

Values are serialized exactly the way FastAPI serializes responses
(pydantic v2 ``model_dump_json``), so what lands in these files is what the
wire carries — including Decimal-as-string and naive-datetime formats.
"""

import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import BaseModel, RootModel

from app.schemas.banking import (
    AccountResponse,
    BalanceResponse,
    EnrollmentResponse,
    InstitutionResponse,
    TransactionResponse,
)
from app.schemas.user import UserResponse

_REPO = Path(__file__).resolve().parent.parent.parent
FIXTURE_DIRS = [
    _REPO / "ios/FinancierKit/Tests/FinancierKitTests/Fixtures/backend",
    _REPO / "frontend/src/types/__fixtures__/backend",
]

_INSTITUTION = InstitutionResponse(id="chase", name="Chase")

FIXTURES: dict[str, BaseModel] = {
    "account.json": AccountResponse(
        id="acc_test123",
        enrollment_id="enr_test123",
        institution=_INSTITUTION,
        name="Premium Checking",
        type="depository",
        subtype="checking",
        currency="USD",
        last_four="4321",
        status="open",
    ),
    "balance.json": BalanceResponse(
        account_id="acc_test123",
        available=Decimal("1234.56"),
        ledger=Decimal("-0.01"),
        updated_at=datetime(2026, 7, 18, 10, 30, 0, 123456, tzinfo=UTC),
    ),
    "balance-nulls.json": BalanceResponse(
        account_id="acc_test123",
        available=None,
        ledger=None,
        updated_at=datetime(2026, 7, 18, 10, 30, 0, tzinfo=UTC),
    ),
    "transaction.json": TransactionResponse(
        id="txn_test123",
        account_id="acc_test123",
        date="2026-07-18",
        description="BLUE BOTTLE COFFEE",
        amount=Decimal("-4.50"),
        status="posted",
        category="dining",
        details={"counterparty": {"name": "BLUE BOTTLE", "type": "organization"}},
    ),
    "transaction-nulls.json": TransactionResponse(
        id="txn_test456",
        account_id="acc_test123",
        date="2026-07-18",
        description="CHECK 1042",
        amount=Decimal("100"),
        status="pending",
        category=None,
        details=None,
    ),
    "enrollment.json": EnrollmentResponse(
        id="enr_test123",
        institution_name="Chase",
        created_at=datetime(2026, 7, 18, 10, 30, 0, 123456, tzinfo=UTC),
        disconnected_at=None,
        state="active",
        recovery_action=None,
    ),
    # Naive datetime — what a plain DB timestamp serializes to (no tz suffix).
    "enrollment-naive-datetime.json": EnrollmentResponse(
        id="enr_test456",
        institution_name="Wells Fargo",
        created_at=datetime(2026, 7, 18, 10, 30, 0),
        disconnected_at=datetime(2026, 7, 19, 8, 0, 0),
        state="disconnected",
        recovery_action="reconnect",
    ),
    "user.json": UserResponse(id="user_test123", email="kelvin@example.com", name="Kelvin"),
    "user-null-name.json": UserResponse(id="user_test456", email="k@example.com", name=None),
    # List endpoints return JSON arrays.
    "accounts-list.json": RootModel[list[AccountResponse]](
        [
            AccountResponse(
                id="acc_test123",
                enrollment_id="enr_test123",
                institution=_INSTITUTION,
                name="Premium Checking",
                type="depository",
                subtype="checking",
                currency="USD",
                last_four="4321",
                status="open",
            )
        ]
    ),
}


def main() -> None:
    for fixtures_dir in FIXTURE_DIRS:
        fixtures_dir.mkdir(parents=True, exist_ok=True)
        for name, model in FIXTURES.items():
            (fixtures_dir / name).write_text(model.model_dump_json(indent=2) + "\n")
        print(f"{len(FIXTURES)} fixtures -> {fixtures_dir}")


if __name__ == "__main__":
    main()
