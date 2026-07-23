"""Daily balance-refresh trigger for Stripe FC accounts.

Transactions are push-based (Stripe auto-refreshes subscribed accounts and
notifies via webhook), but balances refresh on demand — and each refresh is
billed per call, so this runs once a day, not on the 4×/day Teller cadence.
The refresh is async on Stripe's side: results arrive via the
``refreshed_balance`` webhook, which does the actual DB update.
"""

import logging

from app.core.database import SessionLocal
from app.core.stripe_fc import is_configured, stripe_client
from app.models.teller import Account, Enrollment

logger = logging.getLogger(__name__)


def refresh_all_stripe_balances() -> int:
    """Request a balance refresh for every active Stripe-linked account."""
    if not is_configured():
        return 0
    client = stripe_client()
    requested = 0
    with SessionLocal() as db:
        accounts = (
            db.query(Account.id)
            .join(Enrollment, Account.enrollment_id == Enrollment.id)
            .filter(
                Enrollment.provider == "stripe",
                Enrollment.disconnected_at.is_(None),
            )
            .all()
        )
        for (account_id,) in accounts:
            try:
                client.v1.financial_connections.accounts.refresh(
                    account_id, params={"features": ["balance"]}
                )
                requested += 1
            except Exception:
                # One broken account must not stop the rest.
                logger.exception("Balance refresh request failed for %s", account_id)
    logger.info("Requested balance refresh for %d Stripe accounts", requested)
    return requested
