"""Dedicated worker for paid Stripe maintenance.

The web API only reads stored financial data. This separate process owns the
provider calls that refresh balances and reconcile transaction subscriptions.
Durable database state makes retries safe, and the balance-refresh claim
prevents overlapping worker instances from duplicating paid refresh calls.
"""

import asyncio
import logging
from datetime import UTC, datetime, time, timedelta

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging
from app.services.stripe_refresh import refresh_due_balances
from app.services.stripe_subscriptions import reconcile_subscription_states

# Its own process, so it needs its own configuration — it does not inherit the
# API's. This is the process that spends money, so its lines are the ones you
# most want timestamped and searchable after the fact.
configure_logging(settings.LOG_FORMAT)
logger = logging.getLogger(__name__)

MAINTENANCE_AT_UTC = time(hour=12, minute=30)


def seconds_until(target: time, now: datetime) -> float:
    """Seconds from ``now`` until the next daily occurrence of ``target``."""
    candidate = now.replace(hour=target.hour, minute=target.minute, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return (candidate - now).total_seconds()


def run_cost_maintenance() -> None:
    """Run independent jobs so one provider failure never skips the other."""
    try:
        refresh_due_balances()
    except Exception:
        logger.exception("Balance-refresh job failed")

    try:
        with SessionLocal() as db:
            reconcile_subscription_states(db)
    except Exception:
        logger.exception("Transaction-subscription reconciliation failed")


async def run_worker() -> None:
    """Run once at startup, then at the configured UTC time every day."""
    while True:
        await asyncio.to_thread(run_cost_maintenance)
        await asyncio.sleep(seconds_until(MAINTENANCE_AT_UTC, datetime.now(UTC)))


if __name__ == "__main__":
    asyncio.run(run_worker())
