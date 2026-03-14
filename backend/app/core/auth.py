import json
import logging
from base64 import urlsafe_b64decode

from clerk_backend_api import Clerk
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.user import User

logger = logging.getLogger(__name__)

_clerk = Clerk(bearer_auth=settings.CLERK_SECRET_KEY)


def get_current_user_id(request: Request) -> str:
    """Extract the Clerk user ID (sub claim) from the JWT in the Authorization header.

    TODO: Verify JWT signature with Clerk's public keys in production.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )
    token = auth_header.removeprefix("Bearer ")
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = json.loads(urlsafe_b64decode(payload_b64))
        return payload["sub"]
    except (IndexError, KeyError, ValueError, json.JSONDecodeError) as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        ) from e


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
