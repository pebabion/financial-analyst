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

``refresh_user_data`` is the user-initiated counterpart, reached when someone
asks the chat assistant to refresh their accounts (agent tool
``refresh_bank_data`` → ``api/internal.py``). It shares the TTLs and the atomic
claim with the worker, so "refresh my accounts" asked five times in a row costs
exactly one round of calls — the guard is the same one that makes the sweep
safe, which is why this path adds no new way to spend money.

The job is a no-op for free users. Their data is intentionally frozen at the point
their trial ended, which is what makes the free tier cost ~nothing to serve.

Refreshes are asynchronous on Stripe's side; results arrive via the
``refreshed_balance`` webhook, which does the actual DB write.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from math import ceil

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import InstrumentedAttribute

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

# Same reasoning for the transaction feed. Stripe already auto-refreshes
# subscribed accounts about once a day, so asking more often than this buys no
# freshness — only cost and rate-limit pressure.
TRANSACTIONS_TTL = timedelta(hours=24)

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


def _claim_and_refresh(
    db: Session,
    account_ids: list[str],
    *,
    claim_column: InstrumentedAttribute,
    feature: str,
    ttl: timedelta,
) -> int:
    """Atomically claim and refresh each candidate account.

    Candidate selection is intentionally not trusted as the lock: another
    worker may have selected the same row. The conditional UPDATE is the one
    indivisible claim. It is committed before Stripe is called, so only the
    worker that receives the row from RETURNING may spend the API call.

    The stamp remains even when Stripe fails. A timeout is ambiguous — Stripe
    may have accepted the request — so immediate retries could double-bill.
    The next worker pass retries after the normal TTL.

    ``claim_column`` is the per-feature ask-clock, so a balance refresh and a
    transaction refresh claim independently and neither can mask the other.
    This is the only place either one is stamped: one implementation of the
    claim, because it is what stands between a chatty caller and a duplicate
    bill.
    """
    if not account_ids:
        return 0
    client = stripe_client()
    requested = 0
    for account_id in account_ids:
        stale_before = naive_utcnow() - ttl
        claimed = db.execute(
            update(Account)
            .where(
                Account.id == account_id,
                or_(claim_column.is_(None), claim_column < stale_before),
            )
            .values({claim_column: utcnow()})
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
                provider_account_id, params={"features": [feature]}
            )
            requested += 1
        except Exception:
            # One broken account must not stop the rest.
            logger.exception("%s refresh request failed for %s", feature, account_id)
    return requested


def _request_refreshes(db: Session, account_ids: list[str]) -> int:
    """Claim and request a balance refresh for each candidate account."""
    return _claim_and_refresh(
        db,
        account_ids,
        claim_column=Account.balance_refresh_requested_at,
        feature="balance",
        ttl=BALANCE_TTL,
    )


def refresh_due_balances() -> int:
    """Worker job: refresh recently-active Pro users with stale balances."""
    if not is_configured():
        return 0
    with SessionLocal() as db:
        requested = _request_refreshes(db, _due_accounts(db, require_recent_activity=True))
    logger.info("Worker requested balance refresh for %d Stripe accounts", requested)
    return requested


# ── User-initiated refresh (the chat assistant's refresh_bank_data tool) ──────


def _due_transaction_accounts(db: Session, user_id: str) -> list[str]:
    """Account ids whose transaction feed may be asked for again.

    Only one clock here, unlike balances: see the model comment on
    ``transactions_refresh_requested_at``. A refresh that finds no new activity
    writes no rows, so there is no "answer arrived" timestamp that reliably
    advances — the ask-clock is the whole guard.

    Restricted to enrollments that are actually subscribed to the transactions
    feature. Asking Stripe to refresh transactions on an unsubscribed account
    is not something we pay for and not something it will answer; the fix there
    is to resubscribe (a plan concern), not to refresh.
    """
    stale_before = naive_utcnow() - TRANSACTIONS_TTL
    return list(
        db.execute(
            select(Account.id)
            .join(Enrollment, Account.enrollment_id == Enrollment.id)
            .join(User, Enrollment.user_id == User.id)
            .where(
                Enrollment.user_id == user_id,
                Enrollment.disconnected_at.is_(None),
                Enrollment.transactions_subscribed.is_(True),
                Account.superseded_by_account_id.is_(None),
                User.plan == PLAN_PRO,
                or_(
                    Account.transactions_refresh_requested_at.is_(None),
                    Account.transactions_refresh_requested_at < stale_before,
                ),
            )
        )
        .scalars()
        .all()
    )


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


def _retry_after_minutes(db: Session, user_id: str) -> int | None:
    """Minutes until this user's soonest account may be asked again.

    Only meaningful when nothing was due. It turns "no" into "not yet, and here
    is when", which is what lets the assistant say something true rather than
    imply it refreshed something. The oldest stamp is the soonest to lapse, so
    the minimum stamp gives the minimum wait (SQL ``min`` ignores NULLs, and a
    NULL stamp means never-asked, which is never the reason for a wait).
    """
    oldest_balance, oldest_transactions = db.execute(
        select(
            func.min(Account.balance_refresh_requested_at),
            func.min(Account.transactions_refresh_requested_at),
        )
        .join(Enrollment, Account.enrollment_id == Enrollment.id)
        .where(
            Enrollment.user_id == user_id,
            Enrollment.disconnected_at.is_(None),
            Account.superseded_by_account_id.is_(None),
        )
    ).one()

    now = naive_utcnow()
    waits = [
        ttl - (now - stamp)
        for stamp, ttl in ((oldest_balance, BALANCE_TTL), (oldest_transactions, TRANSACTIONS_TTL))
        if stamp is not None and ttl > (now - stamp)
    ]
    if not waits:
        return None
    # Round up: "try again in 0 minutes" would be a lie for anything still due.
    return max(1, ceil(min(waits).total_seconds() / 60))


@dataclass(frozen=True)
class RefreshOutcome:
    """What a user-initiated refresh actually did, in terms the caller can say
    out loud. ``*_requested`` counts are *asks*, never answers: Stripe replies
    asynchronously by webhook, so a nonzero count means in flight, not done."""

    accounts: int
    balances_requested: int
    transactions_requested: int
    retry_after_minutes: int | None
    provider_configured: bool

    @property
    def requested(self) -> int:
        return self.balances_requested + self.transactions_requested


def refresh_user_data(db: Session, user_id: str) -> RefreshOutcome:
    """Ask Stripe for fresh balances and transactions for one user, on request.

    The user-initiated counterpart to the worker sweep, and deliberately built
    from the same parts: the same TTLs, the same claim-before-call, the same
    Pro-plan scoping. A person asking twice is exactly the case those guards
    exist for, so this spends nothing the worker would not have spent — it only
    moves the timing earlier. ``require_recent_activity`` is not applied: the
    user is demonstrably active, they just asked.

    Never raises for the ordinary "nothing to do" cases; the outcome carries
    enough to explain them.
    """
    accounts = _live_accounts(db, user_id)
    if not is_configured():
        logger.warning("Refresh requested for %s but Stripe is not configured", user_id)
        return RefreshOutcome(accounts, 0, 0, None, provider_configured=False)

    balances = _request_refreshes(db, _due_accounts(db, user_id=user_id))
    transactions = _claim_and_refresh(
        db,
        _due_transaction_accounts(db, user_id),
        claim_column=Account.transactions_refresh_requested_at,
        feature="transactions",
        ttl=TRANSACTIONS_TTL,
    )
    outcome = RefreshOutcome(
        accounts=accounts,
        balances_requested=balances,
        transactions_requested=transactions,
        retry_after_minutes=(
            None if balances or transactions else _retry_after_minutes(db, user_id)
        ),
        provider_configured=True,
    )
    logger.info(
        "User-initiated refresh for %s: %d balance, %d transaction request(s) across %d account(s)",
        user_id,
        balances,
        transactions,
        accounts,
    )
    return outcome
