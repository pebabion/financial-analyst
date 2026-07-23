"""Authorization dependencies that scope data access to the current user."""

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.database import CurrentDB
from app.core.entitlements import effective_environment
from app.models.teller import Account, Enrollment
from app.models.user import User


def _active_environment(user_id: str, claims: dict, db: Session) -> str:
    """The user's stored environment, clamped to what they're entitled to."""
    user = db.query(User).filter(User.id == user_id).first()
    return effective_environment(user.teller_environment if user else None, claims)


def get_active_user(user_id: str, claims: dict, db: Session) -> tuple[User, str]:
    """The user row plus their active (entitlement-clamped) environment."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user, effective_environment(user.teller_environment, claims)


def get_user_account_ids(
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
) -> list[str]:
    """Return account IDs for the current user's active enrollments in current env."""
    env = _active_environment(user_id, claims, db)
    rows = (
        db.query(Account.id)
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .filter(
            Enrollment.user_id == user_id,
            Enrollment.disconnected_at.is_(None),
            Enrollment.environment == env,
        )
        .all()
    )
    return [r[0] for r in rows]


def authorize_account(
    account_id: str,
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
) -> str:
    """Verify the account belongs to the current user in the active env, or 404."""
    env = _active_environment(user_id, claims, db)
    exists = (
        db.query(Account.id)
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .filter(
            Account.id == account_id,
            Enrollment.user_id == user_id,
            Enrollment.environment == env,
        )
        .first()
    )
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account_id


UserAccountIds = Depends(get_user_account_ids)
AuthorizedAccount = Depends(authorize_account)
