from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.database import CurrentDB
from app.models.user import User
from app.schemas.user import SettingsResponse, UpdateSettingsRequest

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsResponse)
def get_settings(user_id: str = CurrentUserId, db: Session = CurrentDB):
    user = db.query(User).filter(User.id == user_id).first()
    return SettingsResponse(
        teller_environment=user.teller_environment if user else "sandbox",
    )


@router.put("", response_model=SettingsResponse)
def update_settings(
    body: UpdateSettingsRequest,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.teller_environment = body.teller_environment
        db.commit()
    return SettingsResponse(teller_environment=body.teller_environment)
