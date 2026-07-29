"""Stripe Financial Connections client (replaces the Teller mTLS client).

Read-only bank data: link sessions, account retrieval, transaction
subscriptions, and refreshes. Uses a per-call ``StripeClient`` so tests can
swap it; no module-global api_key mutation.
"""

from stripe import StripeClient

from app.core.config import settings

# Stripe's authorization/relink resources are currently on this documented
# public-preview version. Keep it isolated from ordinary billing/webhook calls
# so adopting the preview does not silently change unrelated API responses.
RELINK_API_VERSION = "2026-06-24.preview"


def stripe_client() -> StripeClient:
    """Client instance; use client.v1.financial_connections.*."""
    return StripeClient(settings.STRIPE_SECRET_KEY)


def stripe_relink_client() -> StripeClient:
    """Client pinned to Stripe's Financial Connections relink preview."""
    return StripeClient(
        settings.STRIPE_SECRET_KEY,
        stripe_version=RELINK_API_VERSION,
    )


def is_configured() -> bool:
    return bool(settings.STRIPE_SECRET_KEY)


def usd_minor_units(value) -> int | None:
    """Amount in minor units from a Stripe currency map ({"usd": 12345}).

    Handles both real StripeObject values (attribute access, no .get()) and
    plain dicts (tests, JSON payloads).
    """
    if value is None:
        return None
    if isinstance(value, dict):
        return value.get("usd")
    return getattr(value, "usd", None)
