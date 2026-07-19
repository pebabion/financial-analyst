import logging

import httpx
from clerk_backend_api import Clerk
from clerk_backend_api.security.types import AuthenticateRequestOptions
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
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
_CurrentDBForAuth = Depends(get_db)


def ensure_user_synced(
    user_id: str = _CurrentUserIdRaw,
    db: Session = _CurrentDBForAuth,
) -> str:
    """Ensure the Clerk user exists in our DB. Fetches from Clerk API on first encounter."""
    existing = db.query(User).filter(User.id == user_id).first()
    if existing:
        return user_id

    try:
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
        user = User(id=user_id, email=email, name=name)
        db.add(user)
        db.commit()
        logger.info("Synced new user %s (%s)", user_id, email)
    except Exception:
        db.rollback()
        logger.exception("Failed to sync user %s from Clerk", user_id)

    return user_id


CurrentUserId = Depends(ensure_user_synced)
