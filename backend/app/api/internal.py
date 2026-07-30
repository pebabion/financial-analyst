"""Internal service-to-service API (not reachable from the internet).

Mounted *without* the ``/api`` prefix on purpose: ``Caddyfile`` proxies only
``/api/*`` and ``/agent/*``, so these routes exist solely on the Compose
network. Authentication is the shared secret in ``core/internal_auth.py``, not
Clerk — this is the second non-Clerk route in the app, after the Stripe webhook,
and like that one it is a security surface.

The caller (the agent's ``refresh_bank_data`` tool) names the user it is acting
for. It may do that because it has already verified that user's Clerk token
itself; the identity it passes comes from its own auth context, never from
model output.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import CurrentDB
from app.core.internal_auth import require_internal_token
from app.services.stripe_refresh import refresh_user_data

router = APIRouter(
    prefix="/internal",
    tags=["internal"],
    dependencies=[Depends(require_internal_token)],
    # Keep it out of the public OpenAPI document.
    include_in_schema=False,
)


class RefreshRequest(BaseModel):
    user_id: str = Field(min_length=1, description="Clerk user id the refresh is for.")


class RefreshResponse(BaseModel):
    """Counts are *asks*, not answers. Stripe refreshes are asynchronous and
    land via ``api/stripe_webhook.py``, so a nonzero count means a refresh is
    in flight — never that fresh data is already readable."""

    accounts: int
    balances_requested: int
    transactions_requested: int
    retry_after_minutes: int | None
    provider_configured: bool


@router.post("/refresh", response_model=RefreshResponse)
def refresh_bank_data(payload: RefreshRequest, db: Session = CurrentDB) -> RefreshResponse:
    """Ask the provider for fresh balances and transactions for one user."""
    outcome = refresh_user_data(db, payload.user_id)
    return RefreshResponse(
        accounts=outcome.accounts,
        balances_requested=outcome.balances_requested,
        transactions_requested=outcome.transactions_requested,
        retry_after_minutes=outcome.retry_after_minutes,
        provider_configured=outcome.provider_configured,
    )
