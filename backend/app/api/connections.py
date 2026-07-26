import logging
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.core.auth import CurrentUserId
from app.core.database import CurrentDB
from app.core.stripe_fc import is_configured, stripe_client
from app.models.banking import Account, Enrollment, ProviderAccount
from app.schemas.banking import EnrollmentResponse
from app.services.stripe_fc import connection_state, recovery_action

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("", response_model=list[EnrollmentResponse])
def list_connections(
    user_id: str = CurrentUserId,
    db: Session = CurrentDB,
):
    enrollments = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == user_id)
        .order_by(Enrollment.created_at.desc())
        .all()
    )
    responses = []
    for enrollment in enrollments:
        state = connection_state(db, enrollment)
        responses.append(
            EnrollmentResponse(
                id=enrollment.id,
                institution_name=enrollment.institution_name,
                created_at=enrollment.created_at,
                disconnected_at=enrollment.disconnected_at,
                state=state,
                recovery_action=recovery_action(state),
            )
        )
    return responses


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

    # Tell Stripe too, or it keeps the accounts subscribed and auto-refreshing
    # (billed) forever. Best-effort: a Stripe hiccup must not block the local
    # disconnect — an already-disconnected account raises and that's fine.
    links = (
        db.query(ProviderAccount)
        .join(Account, ProviderAccount.account_id == Account.id)
        .filter(
            Account.enrollment_id == enrollment.id,
            ProviderAccount.is_current.is_(True),
        )
        .all()
    )
    if is_configured():
        client = stripe_client()
        for link in links:
            try:
                client.v1.financial_connections.accounts.disconnect(link.id)
            except Exception:
                logger.warning("stripe disconnect failed for %s", link.id, exc_info=True)
    for link in links:
        link.status = "disconnected"
        account = db.get(Account, link.account_id)
        if account is not None:
            account.status = "disconnected"

    enrollment.disconnected_at = datetime.now(UTC)
    db.commit()
