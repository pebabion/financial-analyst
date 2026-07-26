"""E2E-ONLY auth stub for exercising the LangGraph platform locally.

Used exclusively by ``langgraph.e2e.json`` (never by the real server config):
accepts ``Bearer e2e-<user_id>`` tokens so platform mechanics (thread
ownership, owner-scoped search, graph execution, RLS) can be verified
end-to-end without a Clerk dev instance. The resource-authorization handlers
are the REAL ones from agent_graph.auth, so owner scoping and the plan/linked-
bank requirements on runs are both tested as shipped.

Entitlement: a user id suffixed ``:free`` stands in for someone without an
active Pro plan or trial. They may still read owner-scoped history, but the
REAL run handler refuses cost-incurring actions.
"""

from langgraph_sdk.auth import Auth

from agent_graph.auth import RUN_PERMISSION, add_owner, authorize_run
from agent_graph.entitlements import PRO_PLAN, can_use_chat

auth = Auth()

auth.on(add_owner)
# Runs additionally require a linked bank; registering the real handler keeps
# the e2e honest about which operations actually cost money.
auth.on.threads.create_run(authorize_run)
auth.on.crons.create(authorize_run)


@auth.authenticate
async def authenticate(headers: dict) -> dict:
    authorization = headers.get(b"authorization") or headers.get("authorization")
    if isinstance(authorization, bytes):
        authorization = authorization.decode()
    if not authorization or not authorization.startswith("Bearer e2e-"):
        raise Auth.exceptions.HTTPException(status_code=401, detail="Invalid e2e token")
    # Token is `e2e-<user_id>[:<plan>]`.
    user_id, _, plan = authorization.removeprefix("Bearer e2e-").partition(":")
    claims = {"sub": user_id, "pla": "" if plan == "free" else PRO_PLAN}
    return {
        "identity": user_id,
        "is_authenticated": True,
        "permissions": [RUN_PERMISSION] if can_use_chat(claims) else [],
    }
