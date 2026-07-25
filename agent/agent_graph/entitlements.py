"""Plan entitlements for the agent service.

**Mirrors ``backend/app/core/entitlements.py`` — keep the two in sync.** That
module is the authoritative copy (the backend owns the schema and the billing
integration); this one exists because the agent is a separately deployed
service that must not import backend code at runtime.
``tests/test_entitlements_drift.py`` fails if the two disagree.

Only the capability the agent actually gates lives here. Clerk Billing puts the
active plan in the session token's ``pla`` claim as ``scope:slug``, and a
trialing user carries the paid plan's claim just like a paying one — so the
free trial needs no special case.
"""

# Clerk plan slug (user scope) for the paid tier.
PRO_PLAN = "u:pro"


def _plans(claims: dict) -> set[str]:
    return {p for p in (claims.get("pla") or "").split(",") if p}


def has_pro(claims: dict) -> bool:
    """Whether the user is on the paid Pro plan, trial included."""
    return PRO_PLAN in _plans(claims)


def can_use_chat(claims: dict) -> bool:
    """Whether the user may talk to the finance agent.

    The agent is the expensive capability — a single analytical turn runs many
    model calls plus web search — so it is Pro-or-trial only. Enforced at
    authentication (``auth.py``) rather than in the graph, so the rejection
    lands before any model call is billed and covers every entrypoint the
    platform exposes: runs, threads, search, crons.
    """
    return has_pro(claims)
