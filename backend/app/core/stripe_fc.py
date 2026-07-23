"""Stripe Financial Connections client (replaces the Teller mTLS client).

Read-only bank data: link sessions, account retrieval, transaction
subscriptions, and refreshes. Uses a per-call ``StripeClient`` so tests can
swap it; no module-global api_key mutation.
"""

from stripe import StripeClient

from app.core.config import settings


def stripe_client() -> StripeClient:
    """Client instance; use client.v1.financial_connections.*."""
    return StripeClient(settings.STRIPE_SECRET_KEY)


def is_configured() -> bool:
    return bool(settings.STRIPE_SECRET_KEY)
