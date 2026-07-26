"""Plan-based entitlements derived from verified Clerk session claims.

Clerk Billing puts the active plan in the session token's ``pla`` claim using
the form ``scope:slug`` (e.g. ``u:pro`` for a user-level Pro plan). We read it
straight from the verified payload — the Python SDK has no ``has()`` helper.

**Free trials are covered by the same claim.** Clerk grants a trialing user
access to the plan's paid features, so ``pla`` carries ``u:pro`` throughout the
trial and every capability below answers the same for trialing and paying
users. That is deliberate: nothing server-side needs to tell them apart. The
distinction is a UI concern (Clerk's ``useSubscription()`` exposes the
``trialing`` status) — and a billing one, since a trialist who never added a
payment method must subscribe manually when the trial ends.

Capabilities are named per product decision rather than collapsed into one
``has_pro()`` call, so a future divergence (say, metered chat on the free tier)
changes one function instead of hunting down call sites.

This module is mirrored by ``agent/agent_graph/entitlements.py`` for the agent
service — keep the two in sync; ``agent/tests`` drift-locks them.
"""

# Clerk plan slug (user scope) for the paid tier.
PRO_PLAN = "u:pro"

# Normalized plan values persisted on ``users.plan`` for the code paths that
# run without a JWT (the daily sweep, downgrade reconciliation).
PLAN_PRO = "pro"
PLAN_FREE = "free"


def _plans(claims: dict) -> set[str]:
    return {p for p in (claims.get("pla") or "").split(",") if p}


def has_pro(claims: dict) -> bool:
    """Whether the user is on the paid Pro plan, trial included."""
    return PRO_PLAN in _plans(claims)


def can_link_bank(claims: dict) -> bool:
    """Whether the user may open a new Financial Connections link session.

    Free and expired-trial users keep the banks they already linked; they just
    cannot add more. Enforced in ``api/stripe_fc.py``.
    """
    return has_pro(claims)


def can_use_chat(claims: dict) -> bool:
    """Whether the user may talk to the finance agent.

    The chat agent is the expensive capability and the paid tier's centre of
    gravity, so it is Pro-or-trial only. The agent service authenticates every
    signed-in user so history remains readable, then enforces this capability
    only when a run or cron is created (``agent/agent_graph/auth.py``). The
    backend serves no chat route.
    """
    return has_pro(claims)


def current_plan(claims: dict) -> str:
    """The normalized plan to persist on ``users.plan``."""
    return PLAN_PRO if has_pro(claims) else PLAN_FREE


def is_pro_plan(plan: str | None) -> bool:
    """Read a persisted ``users.plan`` value.

    NULL means "never synced" — every row predating the column, plus any user
    whose sync failed. It must read as not-Pro so the cost-incurring paths
    (balance refreshes, transaction subscriptions) fail closed rather than
    treating unknown users as paying ones.
    """
    return plan == PLAN_PRO
