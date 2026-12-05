"""Provider-neutral connection state, as shown on the Connections screen."""

from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.banking import Account, Enrollment, ProviderAccount

ConnectionState = Literal["active", "needs_attention", "disconnected"]


def connection_state(db: Session, enrollment: Enrollment) -> ConnectionState:
    """Aggregate the current provider links into one user-facing state."""
    if enrollment.disconnected_at is not None:
        return "disconnected"
    statuses = list(
        db.execute(
            select(ProviderAccount.status)
            .join(Account, ProviderAccount.account_id == Account.id)
            .where(
                Account.enrollment_id == enrollment.id,
                Account.superseded_by_account_id.is_(None),
                ProviderAccount.is_current.is_(True),
            )
        )
        .scalars()
        .all()
    )
    if any(status == "inactive" for status in statuses):
        return "needs_attention"
    if statuses and all(status == "disconnected" for status in statuses):
        return "disconnected"
    return "active"


def recovery_action(state: ConnectionState) -> Literal["relink", "reconnect"] | None:
    if state == "needs_attention":
        return "relink"
    if state == "disconnected":
        return "reconnect"
    return None
