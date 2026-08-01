"""Stripe webhook receiver (security surface).

The ONLY unauthenticated-by-Clerk route: authenticity comes from Stripe's
signature (``Stripe-Signature`` verified against ``STRIPE_WEBHOOK_SECRET``).
Unsigned or mis-signed requests are rejected before any processing.

Processing is idempotent (upserts) and deliberately never returns a 5xx for
internal errors — Stripe would retry-storm; we log and acknowledge instead.
"""

import logging

import stripe
from fastapi import APIRouter, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import CurrentDB
from app.services.stripe_sync import set_connection_state, sync_balance, sync_transactions

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stripe", tags=["stripe"])

_PREFIX = "financial_connections.account."


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = CurrentDB) -> Response:
    payload = await request.body()
    signature = request.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, signature, settings.STRIPE_WEBHOOK_SECRET)
    except Exception:
        logger.warning("Rejected Stripe webhook with invalid signature")
        return Response(status_code=status.HTTP_400_BAD_REQUEST)

    event_type: str = event["type"]
    account_id: str = getattr(event["data"]["object"], "id", "") or ""
    if not event_type.startswith(_PREFIX) or not account_id:
        return Response(status_code=status.HTTP_200_OK)

    action = event_type.removeprefix(_PREFIX)
    try:
        if action == "refreshed_transactions":
            count = sync_transactions(db, account_id)
            logger.info("Stripe webhook: synced %d transactions for %s", count, account_id)
        elif action == "refreshed_balance":
            sync_balance(db, account_id)
            # Logged for the same reason as transactions: without it this
            # branch is silent, so a run of balance webhooks is indistinguishable
            # from no webhooks at all — which is exactly the ambiguity that made
            # a "my account is still stale" report hard to diagnose.
            logger.info("Stripe webhook: synced balance for %s", account_id)
        elif action in ("deactivated", "disconnected", "reactivated"):
            set_connection_state(db, account_id, action)
        # created / upcoming_deactivation / refreshed_ownership: nothing to do.
    except Exception:
        # Acknowledge anyway: our bug must not trigger Stripe's retry storm.
        logger.exception("Stripe webhook processing failed (%s, %s)", event_type, account_id)

    return Response(status_code=status.HTTP_200_OK)
