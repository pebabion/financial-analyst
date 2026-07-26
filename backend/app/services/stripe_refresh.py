"""Background balance refreshes for Stripe Financial Connections accounts.

Stripe bills balances **per successful API call**, so what this module costs is
a function of refresh *cadence*, not of how many accounts exist. The original
implementation refreshed every non-disconnected account once a day regardless
of plan or activity, which meant an abandoned account cost exactly as much as a
daily-active one, forever.

Dashboard reads never call Stripe. A separate maintenance worker periodically
calls ``refresh_due_balances`` for recently-active Pro users only. The worker
atomically claims each due account in Postgres before making the provider call,
so concurrent workers or restarts cannot turn one due refresh into multiple
billed calls.

The job is a no-op for free users. Their data is intentionally frozen at the point
their trial ended, which is what makes the free tier cost ~nothing to serve.

Refreshes are asynchronous on Stripe's side; results arrive via the
``refreshed_balance`` webhook, which does the actual DB write.
"""

import logging
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.clock import naive_utcnow, utcnow
from app.core.database import SessionLocal
from app.core.entitlements import PLAN_PRO
from app.core.stripe_fc import is_configured, stripe_client
from app.models.banking import Account, Balance, Enrollment, ProviderAccount
from app.models.user import User

logger = logging.getLogger(__name__)

# How old a balance must be before another billed refresh is worth it. Stripe
# only refreshes upstream data about once a day anyway, so a shorter TTL buys
# no freshness — just cost.
BALANCE_TTL = timedelta(hours=24)

# How recently a user must have been seen for the safety-net sweep to spend
# money on them. Opening the app updates the durable activity stamp, making a
# returning user eligible for the next worker pass without coupling that read
# request to Stripe.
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

    Two clocks, and both must be stale. ``balances.updated_at`` says when an
    answer last arrived; ``accounts.balance_refresh_requested_at`` says when we
    last asked. Asking is what costs money and the answer arrives later by
    webhook, so judging on the answer alone re-bills on every page load while a
    refresh is in flight — and bills forever if the webhook never lands.
    """
    stale_before = naive_utcnow() - BALANCE_TTL
    query = (
        select(Account.id)
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .join(User, Enrollment.user_id == User.id)
        .outerjoin(Balance, Balance.account_id == Account.id)
        .where(
            Enrollment.disconnected_at.is_(None),
            Account.superseded_by_account_id.is_(None),
            User.plan == PLAN_PRO,
            # No balance row at all means never synced — maximally stale.
            or_(Balance.updated_at.is_(None), Balance.updated_at < stale_before),
            # …but only if we are not already waiting on an answer.
            or_(
                Account.balance_refresh_requested_at.is_(None),
                Account.balance_refresh_requested_at < stale_before,
            ),
        )
    )
    if user_id is not None:
        query = query.where(Enrollment.user_id == user_id)
    if require_recent_activity:
        query = query.where(User.last_active_at >= naive_utcnow() - ACTIVE_WITHIN)
    return list(db.execute(query).scalars().all())


def _request_refreshes(db: Session, account_ids: list[str]) -> int:
    """Atomically claim and refresh each candidate account.

    Candidate selection is intentionally not trusted as the lock: another
    worker may have selected the same row. The conditional UPDATE is the one
    indivisible claim. It is committed before Stripe is called, so only the
    worker that receives the row from RETURNING may spend the API call.

    The stamp remains even when Stripe fails. A timeout is ambiguous — Stripe
    may have accepted the request — so immediate retries could double-bill.
    The next worker pass retries after the normal TTL.
    """
    if not account_ids:
        return 0
    client = stripe_client()
    requested = 0
    for account_id in account_ids:
        stale_before = naive_utcnow() - BALANCE_TTL
        claimed = db.execute(
            update(Account)
            .where(
                Account.id == account_id,
                or_(
                    Account.balance_refresh_requested_at.is_(None),
                    Account.balance_refresh_requested_at < stale_before,
                ),
            )
            .values(balance_refresh_requested_at=utcnow())
            .returning(Account.id)
        ).scalar_one_or_none()
        db.commit()
        if claimed is None:
            continue

        try:
            provider_account_id = db.execute(
                select(ProviderAccount.id).where(
                    ProviderAccount.account_id == account_id,
                    ProviderAccount.is_current.is_(True),
                )
            ).scalar_one_or_none()
            if provider_account_id is None:
                logger.warning("No current provider link for logical account %s", account_id)
                continue
            client.v1.financial_connections.accounts.refresh(
                provider_account_id, params={"features": ["balance"]}
            )
            requested += 1
        except Exception:
            # One broken account must not stop the rest.
            logger.exception("Balance refresh request failed for %s", account_id)
    return requested


def refresh_due_balances() -> int:
    """Worker job: refresh recently-active Pro users with stale balances."""
    if not is_configured():
        return 0
    with SessionLocal() as db:
        requested = _request_refreshes(db, _due_accounts(db, require_recent_activity=True))
    logger.info("Worker requested balance refresh for %d Stripe accounts", requested)
    return requested
