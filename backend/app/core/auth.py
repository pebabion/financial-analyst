import datetime
import logging

import httpx
from clerk_backend_api import Clerk
from clerk_backend_api.security.types import AuthenticateRequestOptions
from fastapi import BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.clock import as_naive_utc, naive_utcnow, utcnow
from app.core.config import settings
from app.core.database import get_db
from app.core.entitlements import current_plan, has_pro
from app.models.user import User

logger = logging.getLogger(__name__)

_clerk = Clerk(bearer_auth=settings.CLERK_SECRET_KEY)


def azp_permitted(payload: dict) -> bool:
    """Browser-equivalent ``azp`` check (mirrored in agent/agent_graph/auth.py
    — keep in sync): a token that names an authorized party must name one of
    ours; a token without ``azp`` passes. Clerk only stamps ``azp`` (a CSRF
    defense for cookie flows) from a browser Origin — tokens minted by the
    native iOS/Android SDKs carry no ``azp``, and the Python SDK's built-in
    check would reject them outright, so the policy lives here instead of in
    ``AuthenticateRequestOptions``.
    """
    azp = payload.get("azp")
    return azp is None or azp in settings.CLERK_AUTHORIZED_PARTIES


def verify_request(request: Request) -> dict:
    """Verify the Clerk session token and return its (trusted) claims.

    Uses Clerk's ``authenticate_request`` to check the JWT signature against
    Clerk's JWKS, then validates the ``azp`` claim via :func:`azp_permitted`.
    The verified payload is cached on ``request.state`` so multiple dependencies
    within one request don't re-verify.
    """
    cached = getattr(request.state, "clerk_payload", None)
    if cached is not None:
        return cached

    # Clerk's SDK expects an httpx-style request; adapt the Starlette request.
    httpx_request = httpx.Request(
        method=request.method,
        url=str(request.url),
        headers=dict(request.headers),
    )
    request_state = _clerk.authenticate_request(
        httpx_request,
        AuthenticateRequestOptions(),
    )

    if not request_state.is_signed_in:
        logger.info("Clerk request authentication failed: %s", request_state.reason)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
        )

    payload = request_state.payload or {}
    if not azp_permitted(payload):
        logger.info("Clerk token rejected: azp %r is not an authorized party", payload.get("azp"))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
        )
    request.state.clerk_payload = payload
    return payload


def get_current_user_id(request: Request) -> str:
    """Return the verified Clerk user ID (``sub`` claim)."""
    payload = verify_request(request)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )
    return user_id


def get_auth_claims(request: Request) -> dict:
    """Return the verified Clerk session claims (incl. billing `pla`/`fea`)."""
    return verify_request(request)


CurrentClaims = Depends(get_auth_claims)
_CurrentUserIdRaw = Depends(get_current_user_id)
_CurrentClaimsForAuth = Depends(get_auth_claims)
_CurrentDBForAuth = Depends(get_db)

# How stale `last_active_at` may get before we spend a write on it. Activity is
# only ever read at day granularity (the 7-day refresh cutoff, the 30-day
# unsubscribe sweep), so an hourly write is far finer than anything needs and
# keeps this off the hot path of every request.
_ACTIVITY_WRITE_INTERVAL = datetime.timedelta(hours=1)


def _fetch_clerk_user(user_id: str) -> User:
    clerk_user = _clerk.users.get(user_id=user_id)
    email = ""
    if clerk_user.email_addresses:
        primary_id = clerk_user.primary_email_address_id
        primary = next(
            (e for e in clerk_user.email_addresses if e.id == primary_id),
            clerk_user.email_addresses[0],
        )
        email = primary.email_address
    name = f"{clerk_user.first_name or ''} {clerk_user.last_name or ''}".strip() or None
    return User(id=user_id, email=email, name=name)


def _returned_from_dormancy(previous_active: datetime.datetime | None) -> bool:
    """Whether this request is a user coming back after the sweep gave up on them.

    The dormancy sweep unsubscribes anyone quiet for long enough — paying users
    included, since a month of silence is churn or dormancy either way. Their
    plan has not changed, so a plan-change trigger alone would never turn their
    transaction feed back on and a returning subscriber would silently stop
    getting data. This is the other half of that sweep.
    """
    from app.services.stripe_subscriptions import DORMANT_AFTER

    if previous_active is None:
        return False  # never seen before: nothing was ever subscribed to restore
    return naive_utcnow() - previous_active >= DORMANT_AFTER


def _sync_plan_and_activity(
    user: User, claims: dict, db: Session
) -> tuple[bool, datetime.datetime | None]:
    """Mirror the verified plan and a coarse activity stamp onto the user row.

    The request path itself never reads these columns — it reads the JWT. They
    exist for the code that runs without one (``services/stripe_refresh.py``'s
    sweep, downgrade reconciliation), which otherwise has no way to tell a
    paying user from a churned one, or an active user from an abandoned account
    still costing us Stripe fees every day.

    Returns ``(plan_changed, previous_last_active)`` — both are reconciliation
    triggers, and the previous stamp is only knowable here, before it is
    overwritten.
    """
    now = utcnow()
    plan = current_plan(claims)
    last_active = as_naive_utc(user.last_active_at)
    plan_changed = user.plan != plan
    activity_stale = last_active is None or naive_utcnow() - last_active >= _ACTIVITY_WRITE_INTERVAL
    if not plan_changed and not activity_stale:
        return False, last_active

    if plan_changed:
        logger.info("Plan change for %s: %s -> %s", user.id, user.plan, plan)
        user.plan = plan
        user.plan_synced_at = now
    user.last_active_at = now
    db.commit()
    return plan_changed, last_active


def ensure_user_synced(
    background: BackgroundTasks,
    user_id: str = _CurrentUserIdRaw,
    claims: dict = _CurrentClaimsForAuth,
    db: Session = _CurrentDBForAuth,
) -> str:
    """Ensure the Clerk user exists in our DB and mirror their plan/activity.

    Fetches the profile from the Clerk API on first encounter. Neither the
    profile fetch nor the plan write may fail a request: the identity is
    already verified, so a degraded sync is preferable to a 500.

    Stripe reconciliation is scheduled as a background task on a plan change
    (upgrades resume transaction syncing, downgrades stop the recurring charge)
    and on a return from dormancy (the sweep unsubscribed them while they were
    away). It runs after the response because it is a loop of network calls,
    and because nothing in the response depends on it.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        try:
            user = _fetch_clerk_user(user_id)
            db.add(user)
            db.commit()
            logger.info("Synced new user %s (%s)", user_id, user.email)
        except Exception:
            db.rollback()
            logger.exception("Failed to sync user %s from Clerk", user_id)
            return user_id

    try:
        plan_changed, previous_active = _sync_plan_and_activity(user, claims, db)
        if plan_changed or _returned_from_dormancy(previous_active):
            background.add_task(_reconcile_stripe_plan, user_id, has_pro(claims))
    except Exception:
        db.rollback()
        logger.exception("Failed to sync plan/activity for %s", user_id)

    return user_id


def _reconcile_stripe_plan(user_id: str, is_pro: bool) -> None:
    """Background task: align Stripe subscriptions with a just-changed plan.

    Opens its own session — the request's is closed by the time this runs — and
    swallows failures, because the daily sweep re-reconciles anyone left behind.
    """
    from app.core.database import SessionLocal
    from app.services.stripe_subscriptions import reconcile_plan

    try:
        with SessionLocal() as db:
            reconcile_plan(db, user_id, is_pro=is_pro)
    except Exception:
        logger.exception("Stripe plan reconciliation failed for %s", user_id)


CurrentUserId = Depends(ensure_user_synced)
