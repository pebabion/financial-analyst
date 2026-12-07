"""Plaid Link endpoints.

Two steps: the client asks for a Link token, runs Plaid Link with it, then
posts the public token back along with the same Link token. Both steps
require a Pro plan or trial.

Plaid calls ``/plaid/webhook`` when an Item has new transactions or needs the
user. That route has no user and no Clerk token: the Plaid-Verification
signature is its only authentication (``services/plaid_webhooks.py``).
"""

import logging
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.authorization import get_active_user, require_link_entitlement
from app.core.database import CurrentDB, SessionLocal
from app.core.plaid import is_configured
from app.models.banking import PlaidItem
from app.schemas.banking import EnrollmentResponse
from app.services.connections import connection_state, recovery_action
from app.services.plaid_link import create_link_token, exchange_public_token
from app.services.plaid_sync import sync_item_in_background
from app.services.plaid_webhooks import WebhookVerificationError, handle_webhook, verify_webhook

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/plaid", tags=["plaid"])


class LinkTokenResponse(BaseModel):
    link_token: str
    expiration: datetime


class ExchangeRequest(BaseModel):
    link_token: str
    public_token: str


def _require_configured() -> None:
    if not is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Bank linking through Plaid is not configured.",
        )


@router.post("/link-token", response_model=LinkTokenResponse)
def link_token(
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    """Issue a Plaid Link token for adding a new bank."""
    _require_configured()
    require_link_entitlement(claims)
    user = get_active_user(user_id, db)
    return LinkTokenResponse(**create_link_token(db, user))


@router.post("/exchange", response_model=EnrollmentResponse, status_code=201)
def exchange(
    body: ExchangeRequest,
    background: BackgroundTasks,
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    """Store the bank the user just linked and its accounts."""
    _require_configured()
    require_link_entitlement(claims)
    user = get_active_user(user_id, db)
    try:
        enrollment = exchange_public_token(db, user.id, body.link_token, body.public_token)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    # First sync right away. Plaid may not have the history ready yet; its
    # SYNC_UPDATES_AVAILABLE webhook brings the rest when it is.
    item_id = db.execute(
        select(PlaidItem.id).where(PlaidItem.enrollment_id == enrollment.id)
    ).scalar_one_or_none()
    if item_id:
        background.add_task(sync_item_in_background, item_id)
    state = connection_state(db, enrollment)
    return EnrollmentResponse(
        id=enrollment.id,
        institution_name=enrollment.institution_name,
        created_at=enrollment.created_at,
        disconnected_at=enrollment.disconnected_at,
        state=state,
        recovery_action=recovery_action(state),
    )


def _apply_webhook(payload: dict) -> str | None:
    with SessionLocal() as db:
        return handle_webhook(db, payload)


@router.post("/webhook", include_in_schema=False)
async def webhook(request: Request, background: BackgroundTasks):
    """Receive a Plaid webhook. Unsigned or stale ones get 401 and do nothing."""
    body = await request.body()
    try:
        # Both may call Plaid or the database; keep them off the event loop.
        payload = await run_in_threadpool(
            verify_webhook, body, request.headers.get("Plaid-Verification")
        )
    except WebhookVerificationError as exc:
        logger.warning("Rejected Plaid webhook: %s", exc)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED) from exc
    item_id = await run_in_threadpool(_apply_webhook, payload)
    if item_id:
        background.add_task(sync_item_in_background, item_id)
    return {"received": True}
