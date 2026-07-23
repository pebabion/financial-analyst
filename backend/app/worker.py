"""ARQ worker configuration for background jobs."""

import logging

from arq.connections import RedisSettings
from arq.cron import cron

from app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def sync_teller_job(ctx: dict) -> None:
    """Run Teller sync. Runs in a thread since the sync uses synchronous httpx + SQLAlchemy."""
    import asyncio

    from app.services.teller_sync import sync_all

    await asyncio.to_thread(sync_all)


async def stripe_balance_refresh_job(ctx: dict) -> None:
    """Request balance refreshes for Stripe FC accounts (results arrive via
    webhook). Once daily — refreshes are billed per call. Transactions need
    no cron at all: Stripe auto-refreshes subscriptions and webhooks us."""
    import asyncio

    from app.services.stripe_refresh import refresh_all_stripe_balances

    await asyncio.to_thread(refresh_all_stripe_balances)


class WorkerSettings:
    functions = [sync_teller_job, stripe_balance_refresh_job]
    cron_jobs = [
        # Teller polling stays until cutover (#104) — iOS still links via Teller.
        cron(sync_teller_job, hour={0, 6, 12, 18}, minute=0),
        # 12:30 UTC: after the midday Teller run, before US morning.
        cron(stripe_balance_refresh_job, hour={12}, minute=30),
    ]
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)
    keep_result = 7 * 24 * 3600  # keep job results for 7 days
