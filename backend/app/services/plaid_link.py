"""Plaid Link: issue Link tokens, exchange public tokens, remove Items.

Flow: the browser asks for a Link token, runs Plaid Link with it, and posts
the resulting public token back *together with the Link token*. The Link token
is how we know which user and intent the attempt belongs to; we store only its
SHA-256. Exchange creates one Enrollment (provider 'plaid') and one PlaidItem.

Every Item is billed monthly until it is removed, so nothing here may lose
track of an access token: it is persisted before anything else can fail, and
if persisting fails we remove the Item at Plaid on the spot.
"""

import hashlib
import json
import logging
from uuid import uuid4

from plaid import ApiException
from plaid.model.accounts_get_request import AccountsGetRequest
from plaid.model.country_code import CountryCode
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.item_remove_request import ItemRemoveRequest
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.link_token_transactions import LinkTokenTransactions
from plaid.model.products import Products
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import as_naive_utc, naive_utcnow, utcnow
from app.core.config import settings
from app.core.plaid import (
    decrypt_access_token,
    encrypt_access_token,
    link_environment,
    plaid_client,
)
from app.models.banking import (
    Account,
    Enrollment,
    PlaidItem,
    PlaidLinkSession,
    ProviderAccount,
)
from app.models.user import User
from app.services.plaid_accounts import upsert_item_accounts

logger = logging.getLogger(__name__)

CLIENT_NAME = "Financier"
# Ask for the most history Plaid allows (730 days). The default is 90; asking
# later means re-linking, which on the Trial plan spends another Item.
DAYS_REQUESTED = 730
# Plaid returns this when the Item is already gone; removal has succeeded.
_ALREADY_REMOVED = {"ITEM_NOT_FOUND"}


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def plaid_error_code(exc: ApiException) -> str | None:
    """Plaid's error_code from an ApiException body, if it has one."""
    try:
        return json.loads(exc.body or "{}").get("error_code")
    except (TypeError, ValueError):
        return None


def create_link_token(db: Session, user: User) -> dict:
    """Issue a Link token for a new connection and record who it is for."""
    environment = link_environment()
    request = {
        "client_name": CLIENT_NAME,
        "language": "en",
        "country_codes": [CountryCode("US")],
        # The Clerk user id: stable and not personal data, as Plaid asks.
        "user": LinkTokenCreateRequestUser(client_user_id=user.id),
        "products": [Products("transactions")],
        "transactions": LinkTokenTransactions(days_requested=DAYS_REQUESTED),
    }
    if settings.PLAID_WEBHOOK_URL:
        request["webhook"] = settings.PLAID_WEBHOOK_URL
    if settings.PLAID_REDIRECT_URI:
        request["redirect_uri"] = settings.PLAID_REDIRECT_URI

    response = plaid_client(environment).link_token_create(LinkTokenCreateRequest(**request))
    db.add(
        PlaidLinkSession(
            link_token_sha256=_sha256(response.link_token),
            user_id=user.id,
            mode="initial",
            environment=environment,
            expires_at=as_naive_utc(response.expiration),
        )
    )
    db.commit()
    return {"link_token": response.link_token, "expiration": response.expiration}


def _remove_at_plaid(environment: str, access_token: str) -> bool:
    try:
        plaid_client(environment).item_remove(ItemRemoveRequest(access_token=access_token))
    except ApiException as exc:
        if plaid_error_code(exc) in _ALREADY_REMOVED:
            return True
        logger.warning("Plaid item_remove failed: %s", plaid_error_code(exc) or exc.status)
        return False
    return True


def exchange_public_token(
    db: Session, user_id: str, link_token: str, public_token: str
) -> Enrollment:
    """Turn a successful Link attempt into a stored connection.

    Idempotent per Link token: a retried request after success returns the
    connection the first one created.
    """
    session = db.execute(
        select(PlaidLinkSession)
        .where(PlaidLinkSession.link_token_sha256 == _sha256(link_token))
        .with_for_update()
    ).scalar_one_or_none()
    if session is None or session.user_id != user_id:
        raise ValueError("Unknown Link session")
    if session.mode != "initial":
        raise ValueError("This Link session does not add a new connection")
    if session.completed_at is not None:
        if session.enrollment_id:
            enrollment = db.get(Enrollment, session.enrollment_id)
            if enrollment is not None:
                return enrollment
        raise ValueError("This Link session was already used")
    if as_naive_utc(session.expires_at) <= naive_utcnow():
        raise ValueError("This Link session has expired; please start again")

    client = plaid_client(session.environment)
    try:
        exchanged = client.item_public_token_exchange(
            ItemPublicTokenExchangeRequest(public_token=public_token)
        )
    except ApiException as exc:
        logger.warning("Plaid public token exchange failed: %s", plaid_error_code(exc))
        raise ValueError("Plaid could not complete this connection; please try again") from exc
    access_token = exchanged.access_token

    try:
        accounts = client.accounts_get(AccountsGetRequest(access_token=access_token))
    except ApiException as exc:
        # The connection is real and billed; keep it. Accounts arrive with the
        # first sync instead.
        logger.warning("Plaid accounts_get after exchange failed: %s", plaid_error_code(exc))
        accounts = None

    item_info = getattr(accounts, "item", None)
    institution_id = getattr(item_info, "institution_id", None)
    institution_name = getattr(item_info, "institution_name", None) or "Bank"

    try:
        enrollment = Enrollment(
            id=f"enr_{uuid4().hex}",
            user_id=user_id,
            institution_id=institution_id or "unknown",
            institution_name=institution_name,
        )
        db.add(enrollment)
        db.flush()
        db.add(
            PlaidItem(
                id=exchanged.item_id,
                enrollment_id=enrollment.id,
                user_id=user_id,
                environment=session.environment,
                access_token_ciphertext=encrypt_access_token(access_token),
                institution_id=institution_id,
            )
        )
        if accounts is not None:
            upsert_item_accounts(db, enrollment, list(accounts.accounts))
        session.enrollment_id = enrollment.id
        session.completed_at = utcnow()
        db.commit()
    except Exception:
        db.rollback()
        # We hold the only copy of a billed credential. Give it back.
        if not _remove_at_plaid(session.environment, access_token):
            logger.error("Could not persist or remove Plaid item %s", exchanged.item_id)
        raise
    db.refresh(enrollment)
    return enrollment


def remove_item(db: Session, item: PlaidItem) -> bool:
    """Remove an Item at Plaid (stops billing) and stamp it. Caller commits."""
    if item.removed_at is not None:
        return True
    if not _remove_at_plaid(item.environment, decrypt_access_token(item.access_token_ciphertext)):
        return False
    item.removed_at = utcnow()
    return True


def disconnect_enrollment(db: Session, enrollment: Enrollment) -> None:
    """Disconnect a connection locally, then remove its Plaid Item.

    The local disconnect always happens. If Plaid removal fails, the Item stays
    unremoved and ``remove_pending_items`` retries it. Caller commits.
    """
    now = utcnow()
    links = db.execute(
        select(ProviderAccount)
        .join(Account, ProviderAccount.account_id == Account.id)
        .where(Account.enrollment_id == enrollment.id, ProviderAccount.is_current.is_(True))
    ).scalars()
    for link in links:
        link.status = "disconnected"
        account = db.get(Account, link.account_id)
        if account is not None:
            account.status = "disconnected"
    enrollment.disconnected_at = now

    item = db.execute(
        select(PlaidItem).where(PlaidItem.enrollment_id == enrollment.id)
    ).scalar_one_or_none()
    if item is not None:
        try:
            remove_item(db, item)
        except Exception:
            logger.exception("Plaid removal failed for enrollment %s", enrollment.id)


def remove_pending_items(db: Session) -> int:
    """Retry removal for every disconnected connection whose Item is still billed."""
    items = (
        db.execute(
            select(PlaidItem)
            .join(Enrollment, PlaidItem.enrollment_id == Enrollment.id)
            .where(Enrollment.disconnected_at.is_not(None), PlaidItem.removed_at.is_(None))
        )
        .scalars()
        .all()
    )
    removed = 0
    for item in items:
        try:
            if remove_item(db, item):
                removed += 1
                db.commit()
        except Exception:
            db.rollback()
            logger.exception("Plaid removal retry failed for item %s", item.id)
    if removed:
        logger.info("Removed %d pending Plaid item(s)", removed)
    return removed
