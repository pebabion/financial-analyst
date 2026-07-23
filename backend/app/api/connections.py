from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.database import CurrentDB
from app.core.entitlements import effective_environment
from app.models.banking import Enrollment
from app.models.user import User
from app.schemas.banking import EnrollmentResponse

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("", response_model=list[EnrollmentResponse])
def list_connections(
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    user = db.query(User).filter(User.id == user_id).first()
    env = effective_environment(user.environment if user else None, claims)
    enrollments = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == user_id, Enrollment.environment == env)
        .order_by(Enrollment.created_at.desc())
        .all()
    )
    return [
        EnrollmentResponse(
            id=e.id,
            institution_name=e.institution_name,
            created_at=e.created_at,
            disconnected_at=e.disconnected_at,
        )
        for e in enrollments
    ]


@router.delete("/{enrollment_id}", status_code=204)
def delete_connection(
    enrollment_id: str,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.id == enrollment_id, Enrollment.user_id == user_id)
        .first()
    )
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    enrollment.disconnected_at = datetime.now(UTC)
    db.commit()
