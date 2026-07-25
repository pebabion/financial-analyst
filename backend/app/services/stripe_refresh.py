"""Balance refreshes for Stripe FC accounts — lazily, and only when they pay off.

Stripe bills balances **per successful API call**, so what this module costs is
a function of refresh *cadence*, not of how many accounts exist. The original
implementation refreshed every non-disconnected account once a day regardless
of plan or activity, which meant an abandoned account cost exactly as much as a
daily-active one, forever.

Two paths now, both filtered by the same predicate:

* ``refresh_balances_if_stale`` — the primary path. The dashboard read triggers
  it as a background task, so we spend a refresh when someone is actually
  looking at the number.
* ``refresh_all_stripe_balances`` — a safety net for users whose data is read
  through the agent or iOS without hitting the dashboard. Narrowly scoped:
  recently-active Pro users only.

Both are no-ops for free users. Their data is intentionally frozen at the point
their trial ended, which is what makes the free tier cost ~nothing to serve.

Refreshes are asynchronous on Stripe's side; results arrive via the
``refreshed_balance`` webhook, which does the actual DB write.
"""

import logging
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.clock import naive_utcnow
from app.core.database import SessionLocal
from app.core.entitlements import PLAN_PRO
from app.core.stripe_fc import is_configured, stripe_client
from app.models.banking import Account, Balance, Enrollment
from app.models.user import User

logger = logging.getLogger(__name__)

# How old a balance must be before another billed refresh is worth it. Stripe
# only refreshes upstream data about once a day anyway, so a shorter TTL buys
# no freshness — just cost.
BALANCE_TTL = timedelta(hours=24)

# How recently a user must have been seen for the safety-net sweep to spend
# money on them. Anyone quieter than this gets refreshed the moment they next
# open the app (via the lazy path), so nothing is actually lost.
ACTIVE_WITHIN = timedelta(days=7)


def _due_accounts(
    db: Session,
    *,
    user_id: str | None = None,
    require_recent_activity: bool = False,
) -> list[str]:
    """Account ids whose balance is stale enough to justify a billed refresh.

    Always scoped to Pro/trialing users on live enrollments. ``users.plan`` is
    NULL for anyone never synced, and NULL fails this predicate — matching
    ``entitlements.is_pro_plan``, which is the point: unknown users must not
    cost us money.
    """
    stale_before = naive_utcnow() - BALANCE_TTL
    query = (
        select(Account.id)
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .join(User, Enrollment.user_id == User.id)
        .outerjoin(Balance, Balance.account_id == Account.id)
        .where(
            Enrollment.disconnected_at.is_(None),
            User.plan == PLAN_PRO,
            # No balance row at all means never synced — maximally stale.
            or_(Balance.updated_at.is_(None), Balance.updated_at < stale_before),
        )
    )
    if user_id is not None:
        query = query.where(Enrollment.user_id == user_id)
    if require_recent_activity:
        query = query.where(User.last_active_at >= naive_utcnow() - ACTIVE_WITHIN)
    return list(db.execute(query).scalars().all())


def _request_refreshes(account_ids: list[str]) -> int:
    if not account_ids:
        return 0
    client = stripe_client()
    requested = 0
    for account_id in account_ids:
        try:
            client.v1.financial_connections.accounts.refresh(
                account_id, params={"features": ["balance"]}
            )
            requested += 1
        except Exception:
            # One broken account must not stop the rest.
            logger.exception("Balance refresh request failed for %s", account_id)
    return requested


def refresh_balances_if_stale(user_id: str) -> int:
    """Refresh one user's stale balances. Safe to call on every dashboard read.

    Opens its own session: this runs as a background task, after the request's
    session has been closed.
    """
    if not is_configured():
        return 0
    with SessionLocal() as db:
        due = _due_accounts(db, user_id=user_id)
    requested = _request_refreshes(due)
    if requested:
        logger.info("Requested %d stale balance refresh(es) for %s", requested, user_id)
    return requested


def refresh_all_stripe_balances() -> int:
    """Daily safety-net sweep: recently-active Pro users with stale balances."""
    if not is_configured():
        return 0
    with SessionLocal() as db:
        due = _due_accounts(db, require_recent_activity=True)
    requested = _request_refreshes(due)
    logger.info("Sweep requested balance refresh for %d Stripe accounts", requested)
    return requested
