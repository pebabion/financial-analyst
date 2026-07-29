"""Stripe Financial Connections sessions and stable app-side connections.

Stripe sessions and ``fca_`` account ids are provider attempts, not durable
financial identities. An Enrollment and its Accounts belong to this app and
survive reauthentication; replaceable provider ids live in ProviderAccount.
"""

import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

import stripe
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


def _identity_name(value: object | None) -> str:
    """Ignore presentation punctuation, while retaining meaningful words."""
    words = "".join(character if character.isalnum() else " " for character in _normalized(value))
    return " ".join(words.split())


def _provider_account_key(account: object) -> tuple[str, ...]:
    """Exact provider metadata used before the conservative fallback."""
    return (
        _normalized(getattr(account, "category", None) or "other"),
        _normalized(getattr(account, "subcategory", None) or "other"),
        _normalized(getattr(account, "last4", None)),
        _normalized(
            getattr(account, "display_name", None)
            or getattr(account, "subcategory", None)
            or "account"
        ),
    )


def _stored_account_key(account: Account) -> tuple[str, ...]:
    return (
        _normalized(account.type),
        _normalized(account.subtype),
        _normalized(account.last_four),
        _normalized(account.name),
    )


def _provider_strong_key(account: object) -> tuple[str, str, str] | None:
    """A stable fallback only when the masked number is actually present."""
    last_four = _normalized(getattr(account, "last4", None))
    if not last_four:
        return None
    return (
        _normalized(getattr(account, "category", None) or "other"),
        last_four,
        _identity_name(
            getattr(account, "display_name", None)
            or getattr(account, "subcategory", None)
            or "account"
        ),
    )


def _stored_strong_key(account: Account) -> tuple[str, str, str] | None:
    last_four = _normalized(account.last_four)
    if not last_four:
        return None
    return (_normalized(account.type), last_four, _identity_name(account.name))


def _resolve_accounts(
    db: Session,
    stored_accounts: list[Account],
    provider_accounts: list[object],
    *,
    allow_relaxed: bool = True,
) -> dict[str, Account]:
    """Resolve provider attempts to stable accounts without guessing.

    Existing provider ids are authoritative. Remaining accounts first match on
    exact metadata. Explicit reconnects may then use category + non-empty last
    four + normalized name, only when that key is unique on both sides.
    Ambiguity aborts rather than selecting the wrong financial account.
    """
    stored_by_id = {account.id: account for account in stored_accounts}
    resolved: dict[str, Account] = {}
    used_account_ids: set[str] = set()
    incoming_by_id: dict[str, object] = {}

    for provider_account in provider_accounts:
        provider_id = str(provider_account.id)
        if provider_id in incoming_by_id:
            raise ValueError("Stripe returned the same account more than once")
        incoming_by_id[provider_id] = provider_account

        provider_link = db.get(ProviderAccount, provider_id)
        if provider_link is None:
            continue
        linked_account = db.get(Account, provider_link.account_id)
        if linked_account is None:
            raise ValueError("Provider account points to a missing account")
        canonical_id = linked_account.superseded_by_account_id or linked_account.id
        account = stored_by_id.get(canonical_id)
        if account is None:
            raise ValueError("Provider account is already linked to another connection")
        if account.id in used_account_ids:
            raise ValueError("Multiple provider accounts resolve to the same account")
        resolved[provider_id] = account
        used_account_ids.add(account.id)

    def match_unique(
        provider_key: Callable[[object], object | None],
        stored_key: Callable[[Account], object | None],
    ) -> None:
        incoming_groups: dict[object, list[tuple[str, object]]] = defaultdict(list)
        stored_groups: dict[object, list[Account]] = defaultdict(list)
        for provider_id, provider_account in incoming_by_id.items():
            if provider_id not in resolved:
                key = provider_key(provider_account)
                if key is not None:
                    incoming_groups[key].append((provider_id, provider_account))
        for account in stored_accounts:
            if account.id not in used_account_ids:
                key = stored_key(account)
                if key is not None:
                    stored_groups[key].append(account)

        for key in incoming_groups.keys() & stored_groups.keys():
            incoming_group = incoming_groups[key]
            stored_group = stored_groups[key]
            if len(incoming_group) != 1 or len(stored_group) != 1:
                raise ValueError(
                    "Could not safely distinguish accounts with the same identity details"
                )
            provider_id, _ = incoming_group[0]
            account = stored_group[0]
            resolved[provider_id] = account
            used_account_ids.add(account.id)

    match_unique(_provider_account_key, _stored_account_key)
    if allow_relaxed:
        match_unique(_provider_strong_key, _stored_strong_key)
    return resolved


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
                Account.superseded_by_account_id.is_(None),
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
                    Account.superseded_by_account_id.is_(None),
                    ProviderAccount.is_current.is_(True),
                    ProviderAccount.status == "active",
                )
            )
            .scalars()
            .all()
        )
        if not stored:
            continue
        try:
            # Without an explicit reconnect target, user intent cannot help us
            # disambiguate coincidentally similar accounts. Active duplicate
            # suppression therefore stays exact/provider-id only.
            resolved = _resolve_accounts(
                db,
                stored,
                provider_accounts,
                allow_relaxed=False,
            )
        except ValueError:
            continue
        if len(resolved) == len(provider_accounts) == len(stored):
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
            Account.superseded_by_account_id.is_(None),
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
        authorization = _authorization_for_enrollment(db, target)
        if authorization:
            mode = "relink"
            params["relink_options"] = {"authorization": authorization}
            client = stripe_relink_client()
        else:
            # Provider preview data can be temporarily unavailable. A normal
            # reauthentication still repairs the app connection.
            mode = "reconnect"

    try:
        provider_session = client.v1.financial_connections.sessions.create(params=params)
    except stripe.StripeError:
        if mode != "relink":
            raise
        logger.warning(
            "Stripe relink session creation failed for %s; falling back to reconnect",
            target.id if target else "unknown",
            exc_info=True,
        )
        mode = "reconnect"
        params.pop("relink_options", None)
        provider_session = stripe_client().v1.financial_connections.sessions.create(params=params)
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


def _relink_authorization(provider_session: object) -> str:
    """Return the successful relink authorization or reject the session."""
    result = getattr(provider_session, "relink_result", None)
    authorization = getattr(result, "authorization", None) if result is not None else None
    if isinstance(authorization, str) and authorization:
        return authorization
    failure_reason = (
        getattr(result, "failure_reason", None) if result is not None else "missing_result"
    )
    logger.warning(
        "Stripe relink session %s did not succeed: %s",
        getattr(provider_session, "id", "unknown"),
        failure_reason or "unknown",
    )
    raise ValueError("The bank could not relink this connection; please try again")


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
    relink_authorization = (
        _relink_authorization(provider_session)
        if session_row is not None and session_row.mode == "relink"
        else None
    )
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
        db.execute(
            select(Account).where(
                Account.enrollment_id == enrollment.id,
                Account.superseded_by_account_id.is_(None),
            )
        )
        .scalars()
        .all()
    )
    resolved_accounts = _resolve_accounts(db, stored_accounts, fc_accounts)
    if stored_accounts and session_row.mode in ("reconnect", "relink") and not resolved_accounts:
        raise ValueError("Reconnected accounts do not match this connection")

    current_links = list(
        db.execute(
            select(ProviderAccount)
            .join(Account, ProviderAccount.account_id == Account.id)
            .where(
                Account.enrollment_id == enrollment.id,
                Account.superseded_by_account_id.is_(None),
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
        account = resolved_accounts.get(str(fc.id))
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
            linked_account = db.get(Account, provider_link.account_id)
            if linked_account is None or linked_account.superseded_by_account_id != account.id:
                raise ValueError("Provider account is already linked to another account")
            provider_link.account_id = account.id
            provider_link.status = fc.status or "active"
            provider_link.is_current = True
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

    account_authorization = next(
        (value for value in (_provider_authorization(fc) for fc in fc_accounts) if value),
        None,
    )
    enrollment.provider_authorization_id = (
        relink_authorization or account_authorization or _retrieve_authorization(fc_accounts[0].id)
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
