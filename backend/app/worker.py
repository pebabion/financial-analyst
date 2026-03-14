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


class WorkerSettings:
    functions = [sync_teller_job]
    cron_jobs = [
        cron(sync_teller_job, hour={0, 6, 12, 18}, minute=0),
    ]
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)
    keep_result = 7 * 24 * 3600  # keep job results for 7 days
