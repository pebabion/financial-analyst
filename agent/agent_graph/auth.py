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
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from agent_graph.config import settings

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

_APP_ENGINE: Engine | None = None


def _app_engine() -> Engine:
    """App-role engine for reading `users` (environment resolution only)."""
    global _APP_ENGINE
    if _APP_ENGINE is None:
        _APP_ENGINE = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
    return _APP_ENGINE


def _stored_environment(user_id: str) -> str | None:
    with _app_engine().connect() as conn:
        row = conn.execute(
            text("SELECT teller_environment FROM users WHERE id = :uid"), {"uid": user_id}
        ).first()
        return row[0] if row else None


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
        AuthenticateRequestOptions(authorized_parties=settings.CLERK_AUTHORIZED_PARTIES),
    )
    if not state.is_signed_in or not (state.payload or {}).get("sub"):
        logger.info("Clerk authentication failed: %s", state.reason)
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


@auth.on
async def add_owner(ctx: Auth.types.AuthContext, value: dict) -> dict:
    """Stamp owner metadata on created resources and scope every operation.

    Applies to all resources (threads, runs, crons, assistants): on create the
    owner is persisted into metadata; the returned filter restricts reads,
    searches, updates, and deletes to resources whose metadata matches.
    """
    metadata = value.setdefault("metadata", {})
    metadata["owner"] = ctx.user.identity
    return {"owner": ctx.user.identity}
