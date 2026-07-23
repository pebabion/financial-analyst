from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.connections import router as connections_router
from app.api.health import router as health_router
from app.api.settings import router as settings_router
from app.api.stripe_fc import router as stripe_fc_router
from app.api.stripe_webhook import router as stripe_webhook_router
from app.api.teller import router as teller_router
from app.api.users import router as users_router
from app.api.worker import router as worker_router
from app.core.config import settings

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

app.include_router(connections_router, prefix="/api")
app.include_router(health_router, prefix="/api")
app.include_router(settings_router, prefix="/api")
app.include_router(stripe_fc_router, prefix="/api")
app.include_router(stripe_webhook_router, prefix="/api")
app.include_router(teller_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(worker_router, prefix="/api")
