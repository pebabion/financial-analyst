"""E2E-ONLY auth stub for exercising the LangGraph platform locally.

Used exclusively by ``langgraph.e2e.json`` (never by the real server config):
accepts ``Bearer e2e-<user_id>`` tokens so platform mechanics (thread
ownership, owner-scoped search, graph execution, RLS) can be verified
end-to-end without a Clerk dev instance. The resource-authorization handler is
the REAL one from agent_graph.auth, so owner scoping is tested as shipped.
"""

from langgraph_sdk.auth import Auth

from agent_graph.auth import add_owner

auth = Auth()

auth.on(add_owner)


@auth.authenticate
async def authenticate(headers: dict) -> dict:
    authorization = headers.get(b"authorization") or headers.get("authorization")
    if isinstance(authorization, bytes):
        authorization = authorization.decode()
    if not authorization or not authorization.startswith("Bearer e2e-"):
        raise Auth.exceptions.HTTPException(status_code=401, detail="Invalid e2e token")
    # Token is `e2e-<user_id>`; tolerate a trailing `:...` from older callers.
    user_id = authorization.removeprefix("Bearer e2e-").partition(":")[0]
    return {
        "identity": user_id,
        "is_authenticated": True,
    }
