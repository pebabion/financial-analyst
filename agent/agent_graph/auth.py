"""LangGraph Server auth: Clerk JWT verification + owner-scoped resources.

``@auth.authenticate`` verifies the Clerk session token (signature against
Clerk's JWKS, ``azp`` against the authorized parties). ``@auth.on`` then stamps
``owner`` metadata onto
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

from agent_graph.config import settings
from agent_graph.db import has_active_enrollment
from agent_graph.entitlements import can_use_chat

logger = logging.getLogger(__name__)

auth = Auth()
RUN_PERMISSION = "chat:run"

_clerk = Clerk(bearer_auth=settings.CLERK_SECRET_KEY)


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


@auth.authenticate
async def authenticate(headers: dict) -> Auth.types.MinimalUserDict:
    """Verify identity and carry cost-incurring permissions into authorization.

    Authentication deliberately stays open to every signed-in user so expired
    customers can read and delete their owner-scoped conversation history.
    Only run and cron creation checks ``chat:run`` below.
    """
    claims = await asyncio.to_thread(verify_clerk_token, headers)
    return {
        "identity": claims["sub"],
        "is_authenticated": True,
        "permissions": [RUN_PERMISSION] if can_use_chat(claims) else [],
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
    actions the owner is persisted into resource metadata; the returned filter
    restricts reads, searches, updates, and deletes to resources whose metadata
    matches the owner.
    """
    if ctx.action in _WRITE_ACTIONS:
        metadata = value.setdefault("metadata", {})
        metadata["owner"] = ctx.user.identity
    return {"owner": ctx.user.identity}


@auth.on.crons.create
@auth.on.threads.create_run
async def authorize_run(ctx: Auth.types.AuthContext, value: dict) -> dict:
    """Starting a run or scheduled run requires Pro and a linked bank.

    Everything expensive lives behind this one action: model calls, thinking
    tokens, web search. Reading, listing, and deleting threads cost nothing, so
    they stay open after a plan expires or the last bank is disconnected.

    The check is not really about entitlement, it is about cost. An account
    with no bank linked has nothing for the agent to answer from (the SQL tool
    would return empty and the prompt already says to go link one), so this
    costs legitimate users nothing — while removing the only way to burn model
    and search budget without ever handing over real bank credentials.

    ⚠️ The most specific handler *replaces* the global one; LangGraph does not
    compose them. So this must re-apply ``add_owner`` itself — without that
    call, runs are created with no owner metadata and escape tenant scoping.
    ``test_auth.py`` pins it.
    """
    if RUN_PERMISSION not in ctx.permissions:
        logger.info("Run denied for %s: no active Pro plan or trial", ctx.user.identity)
        raise Auth.exceptions.HTTPException(
            status_code=403,
            detail="pro_required: the finance assistant requires an active Pro plan or free trial",
        )
    if not await asyncio.to_thread(has_active_enrollment, ctx.user.identity):
        logger.info("Run denied for %s: no linked bank", ctx.user.identity)
        raise Auth.exceptions.HTTPException(
            status_code=403,
            detail="bank_required: connect a bank account before asking the assistant",
        )
    return await add_owner(ctx, value)
