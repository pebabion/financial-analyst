"""Map Plaid accounts and balances onto the app's provider-neutral rows.

The rest of the app (dashboard, agent prompt, iOS) was built on Stripe's
conventions, so Plaid data is translated to them here, once:

* ``type`` uses the app's categories: ``cash``, ``credit``, ``investment``,
  ``other``. Plaid ``depository`` is cash; ``credit`` and ``loan`` are both
  credit (Stripe filed mortgages and lines of credit there too).
* ``subtype`` uses underscores (``credit_card``), as Stripe's did.
* A balance is positive when the money belongs to the account holder. Plaid
  reports what is *owed* on credit and loan accounts as a positive number, so
  those are negated. The agent's net-worth maths depends on this sign.
* Plaid amounts are already in currency units. Never divide by 100.
"""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.clock import as_naive_utc, naive_utcnow
from app.models.banking import Account, Balance, Enrollment, ProviderAccount

_TYPE_MAP = {
    "depository": "cash",
    "credit": "credit",
    "loan": "credit",
    "investment": "investment",
    "brokerage": "investment",
}
_LIABILITY_TYPES = {"credit", "loan"}


def enum_value(value: object | None) -> str | None:
    """Plain string from a Plaid SDK enum (or a plain string, in tests)."""
    if value is None:
        return None
    return str(getattr(value, "value", value))


def app_account_type(plaid_type: str | None) -> str:
    return _TYPE_MAP.get((plaid_type or "").lower(), "other")


def app_subtype(plaid_subtype: str | None) -> str:
    return (plaid_subtype or "other").strip().lower().replace(" ", "_") or "other"


def _money(value: object | None, *, negate: bool) -> Decimal | None:
    if value is None:
        return None
    # The SDK hands us floats; go through str so 0.1 stays 0.1.
    amount = Decimal(str(value))
    return -amount if negate else amount


def upsert_item_accounts(
    db: Session,
    enrollment: Enrollment,
    plaid_accounts: list,
    *,
    now: datetime | None = None,
) -> list[Account]:
    """Create or update an Item's accounts, provider links, and cached balances.

    Plaid ``account_id`` values are stable for the life of an Item (including
    after update mode), so they map one-to-one to ``ProviderAccount`` rows and
    need none of the Stripe re-authentication matching.
    """
    # Naive UTC on write: correct whatever the database session's time zone.
    now = as_naive_utc(now) or naive_utcnow()
    accounts: list[Account] = []
    for plaid_account in plaid_accounts:
        provider_id = str(plaid_account.account_id)
        link = db.get(ProviderAccount, provider_id)
        if link is None:
            account = Account(id=f"acc_{uuid4().hex}", enrollment_id=enrollment.id)
        else:
            account = db.get(Account, link.account_id)
            if account is None or account.enrollment_id != enrollment.id:
                raise ValueError("Plaid account is already linked to another connection")

        plaid_type = enum_value(plaid_account.type)
        balances = getattr(plaid_account, "balances", None)
        currency = (getattr(balances, "iso_currency_code", None) if balances else None) or "USD"

        account.institution_id = enrollment.institution_id
        account.institution_name = enrollment.institution_name
        account.name = (
            plaid_account.name or getattr(plaid_account, "official_name", None) or "Account"
        )
        account.type = app_account_type(plaid_type)
        account.subtype = app_subtype(enum_value(getattr(plaid_account, "subtype", None)))
        account.currency = currency
        account.last_four = (getattr(plaid_account, "mask", None) or "")[-4:]
        account.status = "active"
        account.synced_at = now

        if link is None:
            db.add(account)
            db.flush()
            db.add(ProviderAccount(id=provider_id, account_id=account.id, status="active"))
        else:
            link.status = "active"
            link.is_current = True

        if balances is not None:
            liability = (plaid_type or "").lower() in _LIABILITY_TYPES
            row = db.get(Balance, account.id)
            if row is None:
                row = Balance(account_id=account.id)
                db.add(row)
            # On a card, Plaid's `available` is remaining credit, not money the
            # holder has. Stripe left it empty for credit accounts and the
            # dashboard reads the ledger there, so do the same.
            row.available = (
                None if liability else _money(getattr(balances, "available", None), negate=False)
            )
            row.ledger = _money(getattr(balances, "current", None), negate=liability)
            # Plaid's balances are cached. Use its own timestamp when it gives
            # one, so a cached figure is not presented as fetched just now.
            row.updated_at = as_naive_utc(getattr(balances, "last_updated_datetime", None)) or now
        accounts.append(account)
    return accounts
