"""Stripe Financial Connections link flow (replaces Teller Connect).

Two-step: the frontend requests a session (client_secret feeds Stripe.js
``collectFinancialConnectionsAccounts``), then posts the session id back so
we persist the linked accounts and subscribe them to transaction refreshes.
Passing an enrollment id creates a recovery session for that stable app
connection; omitting it starts an unrelated new connection.
"""

import logging

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.authorization import get_active_user
from app.core.database import CurrentDB
from app.core.entitlements import can_link_bank
from app.core.stripe_fc import is_configured
from app.schemas.banking import EnrollmentResponse
from app.services.stripe_fc import (
    complete_link_session,
    connection_state,
    create_link_session,
    recovery_action,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stripe", tags=["stripe"])


class LinkSessionResponse(BaseModel):
    id: str
    client_secret: str


class CompleteLinkRequest(BaseModel):
    session_id: str


class CreateLinkRequest(BaseModel):
    enrollment_id: str | None = None


def _require_configured() -> None:
    if not is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Bank linking is not configured (STRIPE_SECRET_KEY is missing).",
        )


def _require_link_entitlement(claims: dict) -> None:
    """Gate bank linking on a Pro (or trialing) plan.

    One code for the whole paywall, deliberately: from the session claim alone
    we cannot tell a user who never started a trial from one whose trial ran
    out, and guessing would put the wrong call to action on screen. The client
    knows — Clerk's subscription state distinguishes them — so it picks between
    "Start free trial" and "Upgrade"; we just say the capability is closed.
    """
    if not can_link_bank(claims):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "pro_required",
                "message": "Connecting a bank requires an active Pro plan or free trial.",
            },
        )


@router.post("/link-session", response_model=LinkSessionResponse)
def link_session(
    body: CreateLinkRequest | None = None,
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    """Create a Financial Connections session for the current user."""
    _require_configured()
    _require_link_entitlement(claims)
    user = get_active_user(user_id, db)
    try:
        session = create_link_session(
            db,
            user,
            enrollment_id=body.enrollment_id if body else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return LinkSessionResponse(**session)


@router.post("/link-session/complete", response_model=EnrollmentResponse, status_code=201)
def complete_link(
    body: CompleteLinkRequest,
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    """Persist the accounts the user linked and enable transaction refreshes."""
    _require_configured()
    _require_link_entitlement(claims)
    user = get_active_user(user_id, db)
    try:
        enrollment = complete_link_session(db, user.id, body.session_id)
    except ValueError as exc:
        # Some validations happen after rows have been loaded or staged. Keep a
        # rejected reconnect from leaking partial state into the next request
        # that reuses this database session.
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    state = connection_state(db, enrollment)
    return EnrollmentResponse(
        id=enrollment.id,
        institution_name=enrollment.institution_name,
        created_at=enrollment.created_at,
        disconnected_at=enrollment.disconnected_at,
        state=state,
        recovery_action=recovery_action(state),
    )
