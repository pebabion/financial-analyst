"""Stripe Financial Connections sessions and stable app-side connections.

Stripe sessions and ``fca_`` account ids are provider attempts, not durable
financial identities. An Enrollment and its Accounts belong to this app and
survive reauthentication; replaceable provider ids live in ProviderAccount.
"""

import logging
from collections import defaultdict, deque
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.stripe_fc import stripe_client, stripe_relink_client, usd_minor_units
from app.models.banking import (
    Account,
    Balance,
    Enrollment,
    FinancialConnectionSession,
    ProviderAccount,
)
from app.models.user import User

logger = logging.getLogger(__name__)

CENTS = 100
ConnectionState = Literal["active", "needs_attention", "disconnected"]
SessionMode = Literal["initial", "reconnect", "relink"]


def _normalized(value: object | None) -> str:
    return str(value or "").strip().casefold()


def _provider_account_key(account: object) -> tuple[str, ...]:
    """Identity facts that remain stable when Stripe changes display labels."""
    last_four = _normalized(getattr(account, "last4", None))
    return (
        _normalized(getattr(account, "category", None) or "other"),
        _normalized(getattr(account, "subcategory", None) or "other"),
        last_four
        or _normalized(
            getattr(account, "display_name", None)
            or getattr(account, "subcategory", None)
            or "account"
        ),
    )


def _stored_account_key(account: Account) -> tuple[str, ...]:
    return (
        _normalized(account.type),
        _normalized(account.subtype),
        _normalized(account.last_four) or _normalized(account.name),
    )


def connection_state(db: Session, enrollment: Enrollment) -> ConnectionState:
    """Aggregate the current provider links into one user-facing state."""
    if enrollment.disconnected_at is not None:
        return "disconnected"
    statuses = list(
        db.execute(
            select(ProviderAccount.status)
            .join(Account, ProviderAccount.account_id == Account.id)
            .where(
                Account.enrollment_id == enrollment.id,
                ProviderAccount.is_current.is_(True),
            )
        )
        .scalars()
        .all()
    )
    if any(status == "inactive" for status in statuses):
        return "needs_attention"
    if statuses and all(status == "disconnected" for status in statuses):
        return "disconnected"
    return "active"


def recovery_action(state: ConnectionState) -> Literal["relink", "reconnect"] | None:
    if state == "needs_attention":
        return "relink"
    if state == "disconnected":
        return "reconnect"
    return None


def _find_exact_active_duplicate(
    db: Session, user_id: str, provider_accounts: list[object]
) -> Enrollment | None:
    incoming_institution = _normalized(provider_accounts[0].institution_name)
    incoming = sorted(_provider_account_key(account) for account in provider_accounts)
    candidates = db.execute(
        select(Enrollment).where(
            Enrollment.user_id == user_id,
            Enrollment.disconnected_at.is_(None),
        )
    ).scalars()
    for enrollment in candidates:
        if _normalized(enrollment.institution_name) != incoming_institution:
            continue
        stored = list(
            db.execute(
                select(Account)
                .join(ProviderAccount, ProviderAccount.account_id == Account.id)
                .where(
                    Account.enrollment_id == enrollment.id,
                    ProviderAccount.is_current.is_(True),
                    ProviderAccount.status == "active",
                )
            )
            .scalars()
            .all()
        )
        if not stored:
            continue
        if sorted(_stored_account_key(account) for account in stored) == incoming:
            return enrollment
    return None


def ensure_stripe_customer(db: Session, user: User) -> str:
    if user.stripe_customer_id:
        return user.stripe_customer_id
    customer = stripe_client().v1.customers.create(
        params={"email": user.email, "metadata": {"app_user_id": user.id}}
    )
    user.stripe_customer_id = customer.id
    db.commit()
    return customer.id


def _authorization_for_enrollment(db: Session, enrollment: Enrollment) -> str | None:
    if enrollment.provider_authorization_id:
        return enrollment.provider_authorization_id
    provider_id = db.execute(
        select(ProviderAccount.id)
        .join(Account, ProviderAccount.account_id == Account.id)
        .where(
            Account.enrollment_id == enrollment.id,
            ProviderAccount.is_current.is_(True),
        )
        .limit(1)
    ).scalar_one_or_none()
    if provider_id is None:
        return None
    try:
        provider_account = stripe_relink_client().v1.financial_connections.accounts.retrieve(
            provider_id
        )
        authorization = _provider_authorization(provider_account)
    except Exception:
        logger.warning("Could not retrieve relink authorization for %s", provider_id, exc_info=True)
        return None
    if authorization is not None:
        enrollment.provider_authorization_id = authorization
        db.commit()
    return authorization


def create_link_session(
    db: Session,
    user: User,
    *,
    enrollment_id: str | None = None,
) -> dict:
    """Create an initial, reconnect, or true relink Stripe session."""
    customer_id = ensure_stripe_customer(db, user)
    target: Enrollment | None = None
    mode: SessionMode = "initial"
    params: dict = {
        "account_holder": {"type": "customer", "customer": customer_id},
        "permissions": ["balances", "transactions"],
        "prefetch": ["balances"],
    }
    client = stripe_client()

    if enrollment_id is not None:
        target = db.execute(
            select(Enrollment).where(
                Enrollment.id == enrollment_id,
                Enrollment.user_id == user.id,
            )
        ).scalar_one_or_none()
        if target is None:
            raise ValueError("Connection not found")
        state = connection_state(db, target)
        if state == "active":
            raise ValueError("This connection is already active")
        if state == "needs_attention":
            authorization = _authorization_for_enrollment(db, target)
            if authorization:
                mode = "relink"
                params["relink_options"] = {"authorization": authorization}
                client = stripe_relink_client()
            else:
                # Provider preview data can be temporarily unavailable. A
                # normal reauthentication still repairs the app connection.
                mode = "reconnect"
        else:
            mode = "reconnect"

    provider_session = client.v1.financial_connections.sessions.create(params=params)
    db.add(
        FinancialConnectionSession(
            id=provider_session.id,
            user_id=user.id,
            enrollment_id=target.id if target else None,
            mode=mode,
        )
    )
    db.commit()
    return {"id": provider_session.id, "client_secret": provider_session.client_secret}


def _new_enrollment(user_id: str, institution: str) -> Enrollment:
    return Enrollment(
        id=f"enr_{uuid4().hex}",
        user_id=user_id,
        institution_id=institution.lower().replace(" ", "_"),
        institution_name=institution,
    )


def _new_account(enrollment: Enrollment) -> Account:
    return Account(id=f"acc_{uuid4().hex}", enrollment_id=enrollment.id)


def _provider_authorization(fc_account: object) -> str | None:
    authorization = getattr(fc_account, "authorization", None)
    return authorization if isinstance(authorization, str) and authorization else None


def _retrieve_authorization(provider_account_id: str) -> str | None:
    try:
        account = stripe_relink_client().v1.financial_connections.accounts.retrieve(
            provider_account_id
        )
        return _provider_authorization(account)
    except Exception:
        logger.warning(
            "Could not retrieve authorization for %s",
            provider_account_id,
            exc_info=True,
        )
        return None


def complete_link_session(db: Session, user_id: str, session_id: str) -> Enrollment:
    """Complete a session while keeping app connection/account ids stable."""
    session_row = db.get(FinancialConnectionSession, session_id)
    if session_row is not None:
        if session_row.user_id != user_id:
            raise ValueError("Link session does not belong to this user")
        if session_row.completed_at is not None and session_row.enrollment_id:
            completed = db.get(Enrollment, session_row.enrollment_id)
            if completed is not None:
                return completed

    client = (
        stripe_relink_client()
        if session_row is not None and session_row.mode == "relink"
        else stripe_client()
    )
    provider_session = client.v1.financial_connections.sessions.retrieve(session_id)
    fc_accounts = list(provider_session.accounts.data)
    if not fc_accounts:
        raise ValueError("No accounts were linked in this session")

    db.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one_or_none()

    if session_row is None:
        # Backward compatibility for a session minted immediately before this
        # version deployed. New sessions are always recorded at creation.
        session_row = FinancialConnectionSession(
            id=session_id,
            user_id=user_id,
            mode="initial",
        )
        db.add(session_row)

    enrollment = (
        db.get(Enrollment, session_row.enrollment_id) if session_row.enrollment_id else None
    )
    if enrollment is None and session_row.mode == "initial":
        duplicate = _find_exact_active_duplicate(db, user_id, fc_accounts)
        if duplicate is not None:
            session_row.enrollment_id = duplicate.id
            session_row.completed_at = datetime.now(UTC)
            db.commit()
            logger.info(
                "Ignoring duplicate Stripe link session %s; matches enrollment %s",
                session_id,
                duplicate.id,
            )
            return duplicate

    now = datetime.now(UTC)
    institution = fc_accounts[0].institution_name or "Bank"
    if enrollment is None:
        enrollment = _new_enrollment(user_id, institution)
        db.add(enrollment)
        db.flush()
    elif _normalized(enrollment.institution_name) != _normalized(institution):
        raise ValueError("Reconnected institution does not match this connection")

    stored_accounts = list(
        db.execute(select(Account).where(Account.enrollment_id == enrollment.id)).scalars().all()
    )
    accounts_by_key: dict[tuple[str, ...], deque[Account]] = defaultdict(deque)
    for stored_account in stored_accounts:
        accounts_by_key[_stored_account_key(stored_account)].append(stored_account)
    incoming_keys = {_provider_account_key(fc) for fc in fc_accounts}
    if (
        stored_accounts
        and session_row.mode in ("reconnect", "relink")
        and not incoming_keys.intersection(accounts_by_key)
    ):
        raise ValueError("Reconnected accounts do not match this connection")

    current_links = list(
        db.execute(
            select(ProviderAccount)
            .join(Account, ProviderAccount.account_id == Account.id)
            .where(
                Account.enrollment_id == enrollment.id,
                ProviderAccount.is_current.is_(True),
            )
        )
        .scalars()
        .all()
    )
    was_current = {link.id for link in current_links}
    for link in current_links:
        link.is_current = False
    db.flush()

    current_logical_ids: set[str] = set()
    for fc in fc_accounts:
        key = _provider_account_key(fc)
        matching_accounts = accounts_by_key.get(key)
        account = matching_accounts.popleft() if matching_accounts else None
        if account is None:
            account = _new_account(enrollment)
            db.add(account)

        account.institution_id = enrollment.institution_id
        account.institution_name = fc.institution_name or institution
        account.name = fc.display_name or fc.subcategory or "Account"
        account.type = fc.category or "other"
        account.subtype = fc.subcategory or "other"
        account.currency = "USD"
        account.last_four = fc.last4 or ""
        account.status = fc.status or "active"
        account.synced_at = now
        current_logical_ids.add(account.id)

        provider_link = db.get(ProviderAccount, fc.id)
        if provider_link is None:
            provider_link = ProviderAccount(
                id=fc.id,
                account_id=account.id,
                status=fc.status or "active",
                is_current=True,
            )
            db.add(provider_link)
        elif provider_link.account_id != account.id:
            raise ValueError("Provider account is already linked to another account")
        else:
            provider_link.status = fc.status or "active"
            provider_link.is_current = True

        if fc.id not in was_current:
            stripe_client().v1.financial_connections.accounts.subscribe(
                fc.id, params={"features": ["transactions"]}
            )
        try:
            _upsert_balance(db, account.id, fc)
        except Exception:
            logger.exception("Prefetched balance parse failed for %s", fc.id)

    for account in stored_accounts:
        if account.id not in current_logical_ids:
            account.status = "disconnected"

    authorization = next(
        (value for value in (_provider_authorization(fc) for fc in fc_accounts) if value),
        None,
    )
    enrollment.provider_authorization_id = authorization or _retrieve_authorization(
        fc_accounts[0].id
    )
    enrollment.disconnected_at = None
    enrollment.transactions_subscribed = True
    session_row.enrollment_id = enrollment.id
    session_row.completed_at = now

    db.commit()
    db.refresh(enrollment)
    return enrollment


def _upsert_balance(db: Session, account_id: str, fc_account: object) -> None:
    balance = getattr(fc_account, "balance", None)
    if balance is None:
        return
    cash = getattr(balance, "cash", None)
    available_cents = usd_minor_units(getattr(cash, "available", None)) if cash else None
    ledger_cents = usd_minor_units(getattr(balance, "current", None))

    row = db.get(Balance, account_id)
    if row is None:
        row = Balance(account_id=account_id)
        db.add(row)
    row.available = available_cents / CENTS if available_cents is not None else None
    row.ledger = ledger_cents / CENTS if ledger_cents is not None else None
    row.updated_at = datetime.now(UTC)
