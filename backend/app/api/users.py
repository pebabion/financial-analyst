from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.database import CurrentDB
from app.models.user import User
from app.schemas.user import UserResponse

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
def get_current_user(
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
) -> UserResponse:
    """The authenticated user (synced from Clerk on first encounter)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        # ensure_user_synced creates the row on first request; a miss means
        # the Clerk profile fetch failed. The identity is still verified —
        # return it with what we know.
        return UserResponse(id=user_id, email="")
    return UserResponse(id=user.id, email=user.email, name=user.name)
