"""Plan-based entitlements derived from verified Clerk session claims.

Clerk Billing puts the active plan in the session token's ``pla`` claim using
the form ``scope:slug`` (e.g. ``u:pro`` for a user-level Pro plan). We read it
straight from the verified payload — the Python SDK has no ``has()`` helper.
"""

# Clerk plan slug (user scope) for the paid tier.
PRO_PLAN = "u:pro"


def _plans(claims: dict) -> set[str]:
    return {p for p in (claims.get("pla") or "").split(",") if p}


def has_pro(claims: dict) -> bool:
    """Whether the user is on the paid Pro plan (required to link a bank)."""
    return PRO_PLAN in _plans(claims)
