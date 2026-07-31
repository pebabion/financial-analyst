"""Service-to-service auth for the internal API (security surface).

The agent service has no Clerk token of its own: it holds a *verified* user
identity (its own ``@auth.authenticate`` established it) but nothing it can
present to the backend on that user's behalf. Forwarding the caller's Clerk
token was the alternative and is worse — Clerk session tokens are short-lived
and would have to be persisted into checkpointed run state to be replayable.

So the trust here is between the two services we operate, carried by a shared
secret, and the *user* it acts for is named in the request body. Two things
keep that from being an open user-impersonation endpoint:

* the route lives outside ``/api``, and ``Caddyfile`` only proxies ``/api/*``
  and ``/agent/*`` — so nothing under ``/internal`` is reachable from the
  internet at all, only from inside the Compose network;
* the secret is compared in constant time, and an unset secret disables the
  endpoint rather than opening it.

That second point is the one worth being explicit about: with a plain equality
check against an unset config value, an attacker who reached the route could
authenticate by sending an empty header. Refusing when unconfigured is what
makes a misconfigured deploy fail closed.
"""

import logging
import secrets

from fastapi import Header, HTTPException, status

from app.core.config import settings

logger = logging.getLogger(__name__)

INTERNAL_TOKEN_HEADER = "X-Internal-Token"


def require_internal_token(
    token: str = Header(default="", alias=INTERNAL_TOKEN_HEADER),
) -> None:
    """Reject anything that is not one of our own services.

    Raises 503 when the secret is not configured (the feature is off) and 401
    when it is configured but the caller did not present it.
    """
    expected = settings.INTERNAL_API_TOKEN
    if not expected:
        logger.warning("Internal API called but INTERNAL_API_TOKEN is not configured")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="internal_api_disabled",
        )
    if not secrets.compare_digest(token, expected):
        logger.warning("Internal API call rejected: bad or missing %s", INTERNAL_TOKEN_HEADER)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_internal_token",
        )
