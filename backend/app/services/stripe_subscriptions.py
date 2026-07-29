"""Turn a user's Stripe transaction subscriptions on and off with their plan.

Stripe bills the transactions feature per institution per account holder per
month for as long as an account stays subscribed. Nothing here disconnects or
deletes anything — ``accounts.unsubscribe`` stops the recurring charge and the
auto-refresh while leaving the connection and all synced history intact, so a
returning user is one ``resubscribe`` away from live data again.

That reversibility is what makes it safe to run automatically on a plan
downgrade. The destructive counterpart (``accounts.disconnect``) stays where it
belongs: an explicit user action in ``api/connections.py``.
"""

import logging
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.clock import as_naive_utc, naive_utcnow
from app.core.entitlements import is_pro_plan
from app.core.stripe_fc import is_configured, stripe_client
from app.models.banking import Account, Enrollment, ProviderAccount
from app.models.user import User

logger = logging.getLogger(__name__)

_TRANSACTIONS = ["transactions"]

# How long a user must be silent before we stop paying to keep their
# transaction feed warm. Generous on purpose: unsubscribing is invisible until
# they return, but re-subscribing costs them a sync delay, so this should catch
# the genuinely gone rather than the merely busy.
DORMANT_AFTER = timedelta(days=30)


def _enrollments_to_change(db: Session, user_id: str, *, subscribed: bool) -> list[Enrollment]:
    """Live enrollments not already in the desired state.

    The flag is what keeps this idempotent: a user who downgraded last month
    must not have their accounts re-unsubscribed on every sweep.
    """
    return list(
        db.execute(
            select(Enrollment).where(
                Enrollment.user_id == user_id,
                Enrollment.disconnected_at.is_(None),
                Enrollment.transactions_subscribed.is_(subscribed),
            )
        )
        .scalars()
        .all()
    )


def _apply(db: Session, user_id: str, *, subscribe: bool) -> int:
    """Move a user's live enrollments to the requested subscription state.

    One account's failure must not skip the rest — a partial pass still removes
    most of the cost. An enrollment is only flagged once all of its accounts
    went through, so anything left half-done is retried next time.
    """
    action = "subscribe" if subscribe else "unsubscribe"
    if not is_configured():
        return 0
    enrollments = _enrollments_to_change(db, user_id, subscribed=not subscribe)
    if not enrollments:
        return 0

    client = stripe_client()
    call = getattr(client.v1.financial_connections.accounts, action)
    changed = 0
    for enrollment in enrollments:
        account_ids = list(
            db.execute(
                select(ProviderAccount.id)
                .join(Account, ProviderAccount.account_id == Account.id)
                .where(
                    Account.enrollment_id == enrollment.id,
                    ProviderAccount.is_current.is_(True),
                )
            )
            .scalars()
            .all()
        )
        failed = False
        for account_id in account_ids:
            try:
                call(account_id, params={"features": _TRANSACTIONS})
            except Exception:
                failed = True
                logger.warning("stripe %s failed for %s", action, account_id, exc_info=True)
        if not failed:
            enrollment.transactions_subscribed = subscribe
            changed += 1
    db.commit()

    if changed:
        logger.info("stripe %s transactions for %d enrollment(s) of %s", action, changed, user_id)
    return changed


def unsubscribe_transactions(db: Session, user_id: str) -> int:
    """Stop the recurring transactions charge for a user who is no longer Pro."""
    return _apply(db, user_id, subscribe=False)


def resubscribe_transactions(db: Session, user_id: str) -> int:
    """Resume transaction syncing when a user upgrades (or comes back)."""
    return _apply(db, user_id, subscribe=True)


def reconcile_plan(db: Session, user_id: str, *, is_pro: bool) -> int:
    """Bring a user's Stripe subscriptions in line with the plan they now hold."""
    return (
        resubscribe_transactions(db, user_id) if is_pro else unsubscribe_transactions(db, user_id)
    )


def reconcile_subscription_states(db: Session) -> int:
    """Worker safety net: converge every live enrollment to its desired state.

    Request-time reconciliation provides a fast response to an upgrade,
    downgrade, or return from dormancy, but provider calls can fail. Persisting
    the plan transition means that one-shot hook will not fire again on the next
    request. This daily pass derives the desired state from durable user data
    and retries any enrollment whose flag still disagrees:

    * recently-active Pro/trial users should be subscribed;
    * free, unknown-plan, and dormant users should be unsubscribed.
    """
    if not is_configured():
        return 0

    users = db.execute(
        select(User.id, User.plan, User.last_active_at)
        .join(Enrollment, Enrollment.user_id == User.id)
        .where(Enrollment.disconnected_at.is_(None))
        .distinct()
    ).all()
    now = naive_utcnow()
    total = 0
    for user_id, plan, last_active_at in users:
        last_active = as_naive_utc(last_active_at)
        should_subscribe = (
            is_pro_plan(plan) and last_active is not None and now - last_active < DORMANT_AFTER
        )
        total += reconcile_plan(db, user_id, is_pro=should_subscribe)

    if total:
        logger.info("Reconciled %d transaction-subscription enrollment(s)", total)
    return total


def unsubscribe_dormant_users(db: Session) -> int:
    """Safety net: stop paying for people who are simply gone.

    The plan-change hook only fires when a user makes a request, so anyone who
    cancels and never returns would stay subscribed — and billed — forever.
    This catches them regardless of plan: a Pro subscriber silent for a month
    is either churning or dormant, and either way their transaction feed can be
    switched back on the moment they come back.

    Returns the number of enrollments unsubscribed.
    """
    if not is_configured():
        return 0
    cutoff = naive_utcnow() - DORMANT_AFTER
    dormant = (
        db.execute(
            select(Enrollment.user_id)
            .join(User, Enrollment.user_id == User.id)
            .where(
                Enrollment.disconnected_at.is_(None),
                Enrollment.transactions_subscribed.is_(True),
                # NULL last_active_at means never seen — dormant by definition.
                or_(User.last_active_at.is_(None), User.last_active_at < cutoff),
            )
            .distinct()
        )
        .scalars()
        .all()
    )
    total = sum(unsubscribe_transactions(db, user_id) for user_id in dormant)
    if total:
        logger.info("Unsubscribed %d dormant enrollment(s) across %d user(s)", total, len(dormant))
    return total
