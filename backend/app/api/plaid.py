"""Plaid Link endpoints.

Two steps: the client asks for a Link token, runs Plaid Link with it, then
posts the public token back along with the same Link token. Both steps
require a Pro plan or trial.
"""

from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.authorization import get_active_user, require_link_entitlement
from app.core.database import CurrentDB
from app.core.plaid import is_configured
from app.schemas.banking import EnrollmentResponse
from app.services.connections import connection_state, recovery_action
from app.services.plaid_link import create_link_token, exchange_public_token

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
    state = connection_state(db, enrollment)
    return EnrollmentResponse(
        id=enrollment.id,
        institution_name=enrollment.institution_name,
        created_at=enrollment.created_at,
        disconnected_at=enrollment.disconnected_at,
        state=state,
        recovery_action=recovery_action(state),
    )
