from fastapi import APIRouter, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.database import CurrentDB
from app.core.entitlements import allowed_environments, effective_environment
from app.models.user import User
from app.schemas.user import SettingsResponse, UpdateSettingsRequest

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsResponse)
def get_settings(
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    user = db.query(User).filter(User.id == user_id).first()
    stored = user.environment if user else "sandbox"
    # Clamp to entitlement: a downgraded user falls back to sandbox.
    return SettingsResponse(environment=effective_environment(stored, claims))


@router.put("", response_model=SettingsResponse)
def update_settings(
    body: UpdateSettingsRequest,
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    if body.environment not in allowed_environments(claims):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Live access requires a Pro subscription",
        )
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.environment = body.environment
        db.commit()
    return SettingsResponse(environment=body.environment)
