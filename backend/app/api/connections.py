from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentClaims, CurrentUserId
from app.core.config import settings
from app.core.database import CurrentDB
from app.core.entitlements import effective_environment, has_live_access
from app.models.teller import Enrollment
from app.models.user import User
from app.schemas.teller import CreateEnrollmentRequest, EnrollmentResponse

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("/config")
def get_config():
    return {"application_id": settings.TELLER_APPLICATION_ID}


@router.get("", response_model=list[EnrollmentResponse])
def list_connections(
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    user = db.query(User).filter(User.id == user_id).first()
    env = effective_environment(user.teller_environment if user else None, claims)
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


@router.post("", response_model=EnrollmentResponse, status_code=201)
def create_connection(
    body: CreateEnrollmentRequest,
    claims: dict = CurrentClaims,
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    user = db.query(User).filter(User.id == user_id).first()
    env = user.teller_environment if user else "sandbox"
    # Defense in depth: don't persist a live enrollment without entitlement.
    if env == "production" and not has_live_access(claims):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Live access requires a Pro subscription",
        )
    enrollment = Enrollment(
        id=body.enrollment_id,
        user_id=user_id,
        access_token=body.access_token,
        institution_id=body.institution_id,
        institution_name=body.institution_name,
        environment=env,
    )
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    return EnrollmentResponse(
        id=enrollment.id,
        institution_name=enrollment.institution_name,
        created_at=enrollment.created_at,
        disconnected_at=enrollment.disconnected_at,
    )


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
