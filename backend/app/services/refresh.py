"""User-initiated bank-data refresh (the chat agent's ``refresh_bank_data``).

Transactions already sync by Plaid webhook and once a day. An on-demand
refresh (Plaid's /transactions/refresh, a paid add-on) is not wired, so every
request reports the provider as unavailable. The agent tool turns that into an honest
"refreshing isn't available right now" instead of claiming fresh data. The
outcome shape is the internal API's contract with the agent; keep it when the
Plaid refresh fills this in.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.banking import Account, Enrollment


@dataclass(frozen=True)
class RefreshOutcome:
    """What a refresh actually did. ``*_requested`` counts are asks, never
    answers: provider replies arrive later by webhook."""

    accounts: int
    balances_requested: int
    transactions_requested: int
    retry_after_minutes: int | None
    provider_configured: bool

    @property
    def requested(self) -> int:
        return self.balances_requested + self.transactions_requested


def _live_accounts(db: Session, user_id: str) -> int:
    return (
        db.execute(
            select(func.count(Account.id))
            .join(Enrollment, Account.enrollment_id == Enrollment.id)
            .where(
                Enrollment.user_id == user_id,
                Enrollment.disconnected_at.is_(None),
                Account.superseded_by_account_id.is_(None),
            )
        ).scalar()
        or 0
    )


def refresh_user_data(db: Session, user_id: str) -> RefreshOutcome:
    """Report the user's live accounts; no provider can be asked yet."""
    return RefreshOutcome(
        accounts=_live_accounts(db, user_id),
        balances_requested=0,
        transactions_requested=0,
        retry_after_minutes=None,
        provider_configured=False,
    )
