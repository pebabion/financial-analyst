"""Stripe Financial Connections: link sessions and account persistence.

Flow: create a session for the user's Stripe Customer → frontend collects
accounts with Stripe.js → we persist the session's accounts as an Enrollment
(provider='stripe') + Account rows and subscribe each account to transaction
refreshes (Stripe then auto-refreshes ~daily and notifies via webhook — see
issue #101; no polling).
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.stripe_fc import stripe_client, usd_minor_units
from app.models.banking import Account, Balance, Enrollment
from app.models.user import User

logger = logging.getLogger(__name__)

# Stripe amounts are integer minor units (cents); our columns are dollars.
CENTS = 100


def _normalized(value: object | None) -> str:
    """Provider text normalized for logical-account comparisons."""
    return str(value or "").strip().casefold()


def _provider_account_key(account: object) -> tuple[str, ...]:
    """Stable-enough identity for one account across separate Stripe sessions.

    Stripe creates new ``fca_`` object IDs when the same bank accounts are
    collected again. The user-visible account facts remain the same, so compare
    the complete set using institution, display name, kind, and last four.
    Keeping every field in the key avoids collapsing two legitimately distinct
    accounts merely because they share an institution or last four digits.
    """
    return (
        _normalized(getattr(account, "institution_name", None)),
        _normalized(
            getattr(account, "display_name", None)
            or getattr(account, "subcategory", None)
            or "Account"
        ),
        _normalized(getattr(account, "category", None) or "other"),
        _normalized(getattr(account, "subcategory", None) or "other"),
        _normalized(getattr(account, "last4", None)),
    )


def _stored_account_key(account: Account) -> tuple[str, ...]:
    return (
        _normalized(account.institution_name),
        _normalized(account.name),
        _normalized(account.type),
        _normalized(account.subtype),
        _normalized(account.last_four),
    )


def _find_exact_active_duplicate(
    db: Session, user_id: str, provider_accounts: list[object]
) -> Enrollment | None:
    """Return the existing enrollment when a new session collected the same set.

    Matching the whole multiset is deliberate: institution-only matching would
    prevent a user from adding a genuinely new account at the same bank, while
    set matching would lose multiplicity in the rare case of identical labels.
    Inactive accounts are not reused because reconnecting them is a repair, not
    an accidental duplicate link.
    """
    incoming = sorted(_provider_account_key(account) for account in provider_accounts)
    candidates = db.execute(
        select(Enrollment).where(
            Enrollment.user_id == user_id,
            Enrollment.disconnected_at.is_(None),
        )
    ).scalars()
    for enrollment in candidates:
        stored = list(
            db.execute(select(Account).where(Account.enrollment_id == enrollment.id))
            .scalars()
            .all()
        )
        if not stored or any(account.status != "active" for account in stored):
            continue
        if sorted(_stored_account_key(account) for account in stored) == incoming:
            return enrollment
    return None


def ensure_stripe_customer(db: Session, user: User) -> str:
    """The user's Stripe Customer id, creating the Customer on first use."""
    if user.stripe_customer_id:
        return user.stripe_customer_id
    customer = stripe_client().v1.customers.create(
        params={"email": user.email, "metadata": {"app_user_id": user.id}}
    )
    user.stripe_customer_id = customer.id
    db.commit()
    return customer.id


def create_link_session(db: Session, user: User) -> dict:
    """A Financial Connections session for the frontend's collect flow."""
    customer_id = ensure_stripe_customer(db, user)
    session = stripe_client().v1.financial_connections.sessions.create(
        params={
            "account_holder": {"type": "customer", "customer": customer_id},
            "permissions": ["balances", "transactions"],
            "prefetch": ["balances"],
        }
    )
    return {"id": session.id, "client_secret": session.client_secret}


def complete_link_session(db: Session, user_id: str, session_id: str) -> Enrollment:
    """Persist a completed session's accounts and subscribe them to refreshes.

    Idempotent: re-completing the same session updates rather than duplicates.
    """
    client = stripe_client()
    session = client.v1.financial_connections.sessions.retrieve(session_id)
    fc_accounts = list(session.accounts.data)
    if not fc_accounts:
        raise ValueError("No accounts were linked in this session")

    # Serialize completions for one user so two browser callbacks cannot both
    # pass the duplicate check before either has committed its enrollment.
    db.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one_or_none()

    enrollment = db.get(Enrollment, session_id)
    if enrollment is None:
        duplicate = _find_exact_active_duplicate(db, user_id, fc_accounts)
        if duplicate is not None:
            # Crucially, return before subscribing the newly-created Stripe
            # account objects. They remain unused, so an accidental reconnect
            # creates neither a duplicate app connection nor another recurring
            # sync charge.
            logger.info(
                "Ignoring duplicate Stripe link session %s; matches enrollment %s",
                session_id,
                duplicate.id,
            )
            return duplicate

    now = datetime.now(UTC)
    institution = fc_accounts[0].institution_name or "Bank"
    if enrollment is None:
        enrollment = Enrollment(
            id=session_id,
            user_id=user_id,
            institution_id=institution.lower().replace(" ", "_"),
            institution_name=institution,
        )
        db.add(enrollment)
        db.flush()

    for fc in fc_accounts:
        account = db.get(Account, fc.id)
        if account is None:
            account = Account(id=fc.id, enrollment_id=enrollment.id)
            db.add(account)
        account.institution_id = enrollment.institution_id
        account.institution_name = fc.institution_name or institution
        account.name = fc.display_name or fc.subcategory or "Account"
        account.type = fc.category or "other"  # cash | credit | investment | other
        account.subtype = fc.subcategory or "other"
        account.currency = "USD"
        account.last_four = fc.last4 or ""
        account.status = fc.status or "active"
        account.synced_at = now
        # Subscribe → Stripe auto-refreshes transactions (~daily) and fires
        # refreshed_transactions webhooks; balances refresh lazily on read.
        # Billed per institution per month, so services/stripe_subscriptions.py
        # turns this back off when the user stops paying or goes quiet.
        client.v1.financial_connections.accounts.subscribe(
            fc.id, params={"features": ["transactions"]}
        )
        enrollment.transactions_subscribed = True
        try:
            _upsert_balance(db, fc)
        except Exception:
            # The prefetched balance is a nicety — the daily cron/webhook will
            # populate it; never fail the link over a parse hiccup.
            logger.exception("Prefetched balance parse failed for %s", fc.id)

    db.commit()
    db.refresh(enrollment)
    return enrollment


def _upsert_balance(db: Session, fc_account) -> None:
    """Store the session-prefetched balance, converting cents → dollars."""
    balance = getattr(fc_account, "balance", None)
    if balance is None:
        return
    cash = getattr(balance, "cash", None)
    available_cents = usd_minor_units(getattr(cash, "available", None)) if cash else None
    ledger_cents = usd_minor_units(getattr(balance, "current", None))

    row = db.get(Balance, fc_account.id)
    if row is None:
        row = Balance(account_id=fc_account.id)
        db.add(row)
    row.available = available_cents / CENTS if available_cents is not None else None
    row.ledger = ledger_cents / CENTS if ledger_cents is not None else None
    row.updated_at = datetime.now(UTC)
