"""Stripe Financial Connections link flow (replaces Teller Connect).

Two-step: the frontend requests a session (client_secret feeds Stripe.js
``collectFinancialConnectionsAccounts``), then posts the session id back so
we persist the linked accounts and subscribe them to transaction refreshes.
Teller endpoints in api/connections.py stay alive until cutover (#104) —
the iOS app still links through them.
"""

import logging

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.authorization import get_active_user
from app.core.database import CurrentDB
from app.core.entitlements import has_live_access
from app.core.stripe_fc import is_configured
from app.schemas.banking import EnrollmentResponse
from app.services.stripe_fc import complete_link_session, create_link_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stripe", tags=["stripe"])


class LinkSessionResponse(BaseModel):
    id: str
    client_secret: str


class CompleteLinkRequest(BaseModel):
    session_id: str


def _require_configured() -> None:
    if not is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Bank linking is not configured (STRIPE_SECRET_KEY is missing).",
        )


@router.post("/link-session", response_model=LinkSessionResponse)
def link_session(
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    """Create a Financial Connections session for the current user."""
    _require_configured()
    user, env = get_active_user(user_id, claims, db)
    if env == "production" and not has_live_access(claims):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Live access requires a Pro subscription",
        )
    return LinkSessionResponse(**create_link_session(db, user))


@router.post("/link-session/complete", response_model=EnrollmentResponse, status_code=201)
def complete_link(
    body: CompleteLinkRequest,
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    """Persist the accounts the user linked and enable transaction refreshes."""
    _require_configured()
    user, env = get_active_user(user_id, claims, db)
    if env == "production" and not has_live_access(claims):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Live access requires a Pro subscription",
        )
    try:
        enrollment = complete_link_session(db, user.id, env, body.session_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return EnrollmentResponse(
        id=enrollment.id,
        institution_name=enrollment.institution_name,
        created_at=enrollment.created_at,
        disconnected_at=enrollment.disconnected_at,
    )
