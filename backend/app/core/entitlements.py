"""Plan-based entitlements derived from verified Clerk session claims.

Clerk Billing puts the active plan in the session token's ``pla`` claim using
the form ``scope:slug`` (e.g. ``u:pro`` for a user-level Pro plan). We read it
straight from the verified payload — the Python SDK has no ``has()`` helper.
"""

# Clerk plan slug (user scope) that unlocks the live environment.
PRO_PLAN = "u:pro"

# The environment that requires a paid entitlement. Centralised here so the
# eventual "production" -> "live" rename / Teller-environment mapping is one edit.
LIVE_ENVIRONMENT = "production"


def _plans(claims: dict) -> set[str]:
    return {p for p in (claims.get("pla") or "").split(",") if p}


def has_live_access(claims: dict) -> bool:
    """Whether the user's plan grants access to the live (production) environment."""
    return PRO_PLAN in _plans(claims)


def allowed_environments(claims: dict) -> set[str]:
    """Environments the user may use. Everyone gets sandbox; Pro adds live."""
    envs = {"sandbox"}
    if has_live_access(claims):
        envs.add(LIVE_ENVIRONMENT)
    return envs


def effective_environment(stored: str | None, claims: dict) -> str:
    """The active environment clamped to what the user is entitled to.

    Used on read paths so a downgraded user (Pro cancelled) transparently falls
    back to sandbox instead of seeing stale live data.
    """
    env = stored or "sandbox"
    return env if env in allowed_environments(claims) else "sandbox"
