"""LangGraph Server auth: Clerk JWT verification + owner-scoped resources.

``@auth.authenticate`` verifies the Clerk session token (signature against
Clerk's JWKS, ``azp`` against the authorized parties) and resolves the user's
active Teller environment. ``@auth.on`` then stamps ``owner`` metadata onto
every created resource (threads, runs, crons, assistants) and returns an
owner filter for every operation — so a user can only ever see or touch their
own threads. This is the platform-native replacement for an app-level
conversations table.
"""

import asyncio
import logging

import httpx
from clerk_backend_api import Clerk
from clerk_backend_api.security.types import AuthenticateRequestOptions
from langgraph_sdk.auth import Auth
from sqlalchemy import text

from agent_graph.config import settings
from agent_graph.db import app_engine

logger = logging.getLogger(__name__)

auth = Auth()

_clerk = Clerk(bearer_auth=settings.CLERK_SECRET_KEY)

# ── Entitlements ────────────────────────────────────────────────────
# Mirrors backend/app/core/entitlements.py (the authoritative copy) — the
# environment clamp must match what the REST API enforces. Keep in sync.

PRO_PLAN = "u:pro"
LIVE_ENVIRONMENT = "production"


def allowed_environments(claims: dict) -> set[str]:
    """Environments the user may use. Everyone gets sandbox; Pro adds live."""
    plans = {p for p in (claims.get("pla") or "").split(",") if p}
    envs = {"sandbox"}
    if PRO_PLAN in plans:
        envs.add(LIVE_ENVIRONMENT)
    return envs


def effective_environment(stored: str | None, claims: dict) -> str:
    """The active environment clamped to what the user is entitled to."""
    env = stored or "sandbox"
    return env if env in allowed_environments(claims) else "sandbox"


# ── Identity ────────────────────────────────────────────────────────


def _stored_environment(user_id: str) -> str | None:
    with app_engine().connect() as conn:
        row = conn.execute(
            text("SELECT teller_environment FROM users WHERE id = :uid"), {"uid": user_id}
        ).first()
        return row[0] if row else None


def azp_permitted(payload: dict) -> bool:
    """Browser-equivalent ``azp`` check (mirrors backend/app/core/auth.py, the
    authoritative copy — keep in sync): a token that names an authorized party
    must name one of ours; a token without ``azp`` passes. Clerk only stamps
    ``azp`` (a CSRF defense for cookie flows) from a browser Origin — tokens
    minted by the native iOS/Android SDKs carry no ``azp``, and the Python
    SDK's built-in check would reject them outright, so the policy lives here
    instead of in ``AuthenticateRequestOptions``.
    """
    azp = payload.get("azp")
    return azp is None or azp in settings.CLERK_AUTHORIZED_PARTIES


def verify_clerk_token(headers: dict) -> dict:
    """Verify the bearer token against Clerk and return its (trusted) claims.

    Raises ``Auth.exceptions.HTTPException`` (401) when missing or invalid.
    """
    authorization = headers.get(b"authorization") or headers.get("authorization")
    if isinstance(authorization, bytes):
        authorization = authorization.decode()
    if not authorization:
        raise Auth.exceptions.HTTPException(status_code=401, detail="Missing authorization header")

    # Clerk's SDK verifies from an httpx-style request; only headers matter.
    request = httpx.Request(
        "GET",
        "http://agent.internal/",
        headers={
            "authorization": authorization,
        },
    )
    state = _clerk.authenticate_request(
        request,
        AuthenticateRequestOptions(),
    )
    if not state.is_signed_in or not (state.payload or {}).get("sub"):
        logger.info("Clerk authentication failed: %s", state.reason)
        raise Auth.exceptions.HTTPException(status_code=401, detail="Invalid token")
    if not azp_permitted(state.payload):
        logger.info(
            "Clerk token rejected: azp %r is not an authorized party", state.payload.get("azp")
        )
        raise Auth.exceptions.HTTPException(status_code=401, detail="Invalid token")
    return state.payload


class FinanceUserDict(Auth.types.MinimalUserDict):
    environment: str


@auth.authenticate
async def authenticate(headers: dict) -> FinanceUserDict:
    """Clerk user id becomes the identity; the active environment rides along
    so the graph's SQL tool can scope RLS without another lookup."""
    claims = await asyncio.to_thread(verify_clerk_token, headers)
    user_id = claims["sub"]
    stored = await asyncio.to_thread(_stored_environment, user_id)
    return {
        "identity": user_id,
        "environment": effective_environment(stored, claims),
        "is_authenticated": True,
    }


# ── Resource authorization ──────────────────────────────────────────


# Actions whose payload carries resource metadata to persist. On "search",
# value["metadata"] is the CLIENT'S QUERY — stamping into it would silently
# narrow every search (e.g. hide threads created before a new key existed).
_WRITE_ACTIONS = {"create", "create_run", "update"}


@auth.on
async def add_owner(ctx: Auth.types.AuthContext, value: dict) -> dict:
    """Stamp owner metadata on created resources and scope every operation.

    Applies to all resources (threads, runs, crons, assistants): on write
    actions the owner + environment are persisted into resource metadata;
    the returned filter restricts reads, searches, updates, and deletes to
    resources whose metadata matches the owner. Filtering is by owner ONLY —
    environment is attribution (for llm_calls), not an access boundary.
    """
    if ctx.action in _WRITE_ACTIONS:
        metadata = value.setdefault("metadata", {})
        metadata["owner"] = ctx.user.identity
        environment = getattr(ctx.user, "environment", None)
        if environment is None and hasattr(ctx.user, "get"):
            environment = ctx.user.get("environment")
        if environment:
            metadata["environment"] = environment
    return {"owner": ctx.user.identity}
