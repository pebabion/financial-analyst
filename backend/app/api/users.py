from fastapi import APIRouter

from app.schemas.user import UserResponse

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
def get_current_user() -> UserResponse:
    """Get the current authenticated user. Placeholder implementation."""
    return UserResponse(id="placeholder", email="user@example.com")
