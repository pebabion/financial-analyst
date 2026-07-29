"""Authorization dependencies that scope data access to the current user."""

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.database import CurrentDB
from app.models.banking import Account, Enrollment
from app.models.user import User


def get_active_user(user_id: str, db: Session) -> User:
    """The current user row, or 404."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def get_user_account_ids(
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
) -> list[str]:
    """Return account IDs for the current user's active enrollments."""
    rows = (
        db.query(Account.id)
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .filter(
            Enrollment.user_id == user_id,
            Enrollment.disconnected_at.is_(None),
            Account.superseded_by_account_id.is_(None),
        )
        .all()
    )
    return [r[0] for r in rows]


def authorize_account(
    account_id: str,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
) -> str:
    """Verify the account belongs to the current user, or 404."""
    exists = (
        db.query(Account.id)
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .filter(
            Account.id == account_id,
            Enrollment.user_id == user_id,
            Account.superseded_by_account_id.is_(None),
        )
        .first()
    )
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account_id


UserAccountIds = Depends(get_user_account_ids)
AuthorizedAccount = Depends(authorize_account)
