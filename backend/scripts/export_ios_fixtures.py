"""Export JSON fixtures from the backend's pydantic response schemas for the
iOS drift-lock: FinancierKit's Swift models must decode every file this
script writes (see ios/FinancierKit/Tests/FinancierKitTests/FixtureTests).

Run via `just ios-fixtures` after changing anything in app/schemas/, then
re-run `just ios-test` — a field rename that would break the iOS app fails
there instead of on someone's phone.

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

from app.schemas.teller import (
    AccountResponse,
    BalanceResponse,
    EnrollmentResponse,
    InstitutionResponse,
    TransactionResponse,
)
from app.schemas.user import SettingsResponse, UserResponse

FIXTURES_DIR = (
    Path(__file__).resolve().parent.parent.parent
    / "ios/FinancierKit/Tests/FinancierKitTests/Fixtures/backend"
)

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
    ),
    "balance-nulls.json": BalanceResponse(account_id="acc_test123", available=None, ledger=None),
    "transaction.json": TransactionResponse(
        id="txn_test123",
        account_id="acc_test123",
        date="2026-07-18",
        description="BLUE BOTTLE COFFEE",
        amount=Decimal("-4.50"),
        status="posted",
        type="card_payment",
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
        type="check",
        category=None,
        details=None,
    ),
    "enrollment.json": EnrollmentResponse(
        id="enr_test123",
        institution_name="Chase",
        created_at=datetime(2026, 7, 18, 10, 30, 0, 123456, tzinfo=UTC),
        disconnected_at=None,
    ),
    # Naive datetime — what a plain DB timestamp serializes to (no tz suffix).
    "enrollment-naive-datetime.json": EnrollmentResponse(
        id="enr_test456",
        institution_name="Wells Fargo",
        created_at=datetime(2026, 7, 18, 10, 30, 0),
        disconnected_at=datetime(2026, 7, 19, 8, 0, 0),
    ),
    "user.json": UserResponse(id="user_test123", email="kelvin@example.com", name="Kelvin"),
    "user-null-name.json": UserResponse(id="user_test456", email="k@example.com", name=None),
    "settings-sandbox.json": SettingsResponse(teller_environment="sandbox"),
    "settings-production.json": SettingsResponse(teller_environment="production"),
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
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    for name, model in FIXTURES.items():
        (FIXTURES_DIR / name).write_text(model.model_dump_json(indent=2) + "\n")
        print(f"wrote {name}")
    print(f"\n{len(FIXTURES)} fixtures -> {FIXTURES_DIR}")


if __name__ == "__main__":
    main()
