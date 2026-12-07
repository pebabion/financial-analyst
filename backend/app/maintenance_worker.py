"""Dedicated worker for paid bank-provider maintenance.

The web API only reads stored financial data. This separate process owns the
provider calls that cost money (refreshes, cleanup of billed connections), on
a daily schedule. Each job is independent: one failing never skips the rest.

Jobs register in ``JOBS``: retry removing the Plaid Items of disconnected
connections (each billed monthly until Plaid confirms it is gone), then sync
every live Item's transactions as a safety net for missed webhooks.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta

from app.core.database import SessionLocal
from app.services.plaid_link import remove_pending_items
from app.services.plaid_sync import sync_all_items

logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)

MAINTENANCE_AT_UTC = time(hour=12, minute=30)


def _remove_pending_plaid_items() -> None:
    with SessionLocal() as db:
        remove_pending_items(db)


def _sync_plaid_transactions() -> None:
    # Webhooks drive syncing; this catches any Plaid sent while we were down.
    # /transactions/sync is not billed per call.
    with SessionLocal() as db:
        sync_all_items(db)


# (name, job) pairs run in order by run_cost_maintenance.
JOBS: list[tuple[str, Callable[[], None]]] = [
    ("plaid-item-removal", _remove_pending_plaid_items),
    ("plaid-transactions-sync", _sync_plaid_transactions),
]


def seconds_until(target: time, now: datetime) -> float:
    """Seconds from ``now`` until the next daily occurrence of ``target``."""
    candidate = now.replace(hour=target.hour, minute=target.minute, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return (candidate - now).total_seconds()


def run_cost_maintenance() -> None:
    """Run every job; log and continue past failures."""
    for name, job in JOBS:
        try:
            job()
        except Exception:
            logger.exception("Maintenance job %s failed", name)


async def run_worker() -> None:
    """Run once at startup, then at the configured UTC time every day."""
    while True:
        await asyncio.to_thread(run_cost_maintenance)
        await asyncio.sleep(seconds_until(MAINTENANCE_AT_UTC, datetime.now(UTC)))


if __name__ == "__main__":
    asyncio.run(run_worker())
