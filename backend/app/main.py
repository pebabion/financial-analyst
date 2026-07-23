import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime, time, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.banking import router as banking_router
from app.api.connections import router as connections_router
from app.api.health import router as health_router
from app.api.settings import router as settings_router
from app.api.stripe_fc import router as stripe_fc_router
from app.api.stripe_webhook import router as stripe_webhook_router
from app.api.users import router as users_router
from app.core.config import settings

# Uvicorn only configures its own loggers; without this, app-level INFO
# lines (webhook sync results, refresh counts) never reach `docker logs`.
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)

# Daily Stripe balance-refresh time (UTC). Transactions need no schedule at
# all — Stripe auto-refreshes subscribed accounts and notifies via webhook.
REFRESH_AT_UTC = time(hour=12, minute=30)


def seconds_until(target: time, now: datetime) -> float:
    """Seconds from ``now`` until the next daily occurrence of ``target``."""
    candidate = now.replace(hour=target.hour, minute=target.minute, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return (candidate - now).total_seconds()


async def _daily_balance_refresh_loop() -> None:
    """In-process replacement for the retired ARQ worker: one API-billed
    balance refresh per account per day (results arrive via webhook)."""
    from app.services.stripe_refresh import refresh_all_stripe_balances

    while True:
        await asyncio.sleep(seconds_until(REFRESH_AT_UTC, datetime.now(UTC)))
        try:
            await asyncio.to_thread(refresh_all_stripe_balances)
        except Exception:
            logger.exception("Daily balance refresh failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_daily_balance_refresh_loop())
    yield
    task.cancel()


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(banking_router, prefix="/api")
app.include_router(connections_router, prefix="/api")
app.include_router(health_router, prefix="/api")
app.include_router(settings_router, prefix="/api")
app.include_router(stripe_fc_router, prefix="/api")
app.include_router(stripe_webhook_router, prefix="/api")
app.include_router(users_router, prefix="/api")
