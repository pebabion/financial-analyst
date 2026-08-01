from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.banking import router as banking_router
from app.api.connections import router as connections_router
from app.api.health import router as health_router
from app.api.internal import router as internal_router
from app.api.stripe_fc import router as stripe_fc_router
from app.api.stripe_webhook import router as stripe_webhook_router
from app.api.users import router as users_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.sentry import configure_sentry

# Uvicorn only configures its own loggers; without this, app-level INFO lines
# (webhook sync results, refresh counts) never reach `docker logs` — and they
# reach it timestamped and parseable rather than as bare text.
configure_logging(settings.LOG_FORMAT)

# Before the app exists, so that anything raised during startup is reported.
configure_sentry()


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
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
app.include_router(stripe_fc_router, prefix="/api")
app.include_router(stripe_webhook_router, prefix="/api")
app.include_router(users_router, prefix="/api")

# Deliberately NOT under /api: Caddy proxies only /api/* and /agent/*, so this
# router is reachable from the Compose network and nowhere else. Auth is the
# shared internal secret (app/core/internal_auth.py), not Clerk.
app.include_router(internal_router)
