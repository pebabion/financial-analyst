"""Dedicated worker for paid bank-provider maintenance.

The web API only reads stored financial data. This separate process owns the
provider calls that cost money (refreshes, cleanup of billed connections), on
a daily schedule. Each job is independent: one failing never skips the rest.

Stripe's jobs were removed with Stripe; Plaid's are registered in ``JOBS`` as
they land.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta

logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)

MAINTENANCE_AT_UTC = time(hour=12, minute=30)

# (name, job) pairs run in order by run_cost_maintenance.
JOBS: list[tuple[str, Callable[[], None]]] = []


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
