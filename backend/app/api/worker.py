"""API endpoints for monitoring the ARQ worker and managing jobs."""

import pickle
from datetime import UTC, datetime

from arq.connections import ArqRedis, RedisSettings, create_pool
from arq.constants import (
    default_queue_name,
    health_check_key_suffix,
    result_key_prefix,
)
from fastapi import APIRouter, HTTPException

from app.core.auth import CurrentUserId
from app.core.config import settings
from app.schemas.worker import (
    JobResponse,
    TriggerSyncResponse,
    WorkerHealthResponse,
    WorkerStatus,
)

router = APIRouter(prefix="/worker", tags=["worker"])


async def _get_redis() -> ArqRedis:
    return await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))


def _ms_to_datetime(ms: int | float | None) -> datetime | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


@router.get("/health", response_model=WorkerHealthResponse)
async def worker_health(user_id: str = CurrentUserId):
    """Check if the ARQ worker is alive by reading its health-check key."""
    redis = await _get_redis()
    try:
        health_key = default_queue_name + health_check_key_suffix
        value = await redis.get(health_key)
        if value is None:
            return WorkerHealthResponse(status=WorkerStatus.offline)
        # ARQ stores e.g. "Mar-13 15:30:00 j_complete=5 j_failed=0 j_retried=0 j_ongoing=0 queued=0"
        info = value.decode() if isinstance(value, bytes) else value
        parts = dict(p.split("=") for p in info.split() if "=" in p)
        timestamp = " ".join(p for p in info.split() if "=" not in p)
        return WorkerHealthResponse(
            status=WorkerStatus.online,
            last_heartbeat=timestamp,
            jobs_complete=int(parts.get("j_complete", 0)),
            jobs_failed=int(parts.get("j_failed", 0)),
            jobs_retried=int(parts.get("j_retried", 0)),
            jobs_ongoing=int(parts.get("j_ongoing", 0)),
            queued=int(parts.get("queued", 0)),
        )
    finally:
        await redis.aclose()


@router.get("/jobs", response_model=list[JobResponse])
async def list_jobs(user_id: str = CurrentUserId):
    """List recent job results from Redis."""
    redis = await _get_redis()
    try:
        results: list[JobResponse] = []

        # Scan for completed/failed job results (ARQ stores as pickle)
        async for key in redis.scan_iter(match=f"{result_key_prefix}*"):
            raw = await redis.get(key)
            if raw is None:
                continue
            try:
                data = pickle.loads(raw)
            except Exception:
                continue

            results.append(
                JobResponse(
                    job_id=data.get("id", ""),
                    function=data.get("f", ""),
                    success=data.get("s"),
                    enqueue_time=_ms_to_datetime(data.get("et")),
                    start_time=_ms_to_datetime(data.get("st")),
                    finish_time=_ms_to_datetime(data.get("ft")),
                )
            )

        # Scan for queued jobs (also pickle)
        queue_jobs = await redis.lrange(default_queue_name, 0, -1)
        for raw_job in queue_jobs:
            try:
                data = pickle.loads(raw_job)
            except Exception:
                continue
            results.append(
                JobResponse(
                    job_id=data.get("id", ""),
                    function=data.get("f", ""),
                    success="queued",
                    enqueue_time=_ms_to_datetime(data.get("et")),
                    start_time=None,
                    finish_time=None,
                )
            )

        results.sort(
            key=lambda r: r.finish_time or r.enqueue_time or datetime.min.replace(tzinfo=UTC),
            reverse=True,
        )
        return results
    finally:
        await redis.aclose()


@router.post("/sync", response_model=TriggerSyncResponse)
async def trigger_sync(user_id: str = CurrentUserId):
    """Manually enqueue a Teller sync job."""
    redis = await _get_redis()
    try:
        job = await redis.enqueue_job("sync_teller_job")
        if job is None:
            raise HTTPException(status_code=409, detail="Job already queued or running")
        return TriggerSyncResponse(job_id=job.job_id, status="queued")
    finally:
        await redis.aclose()
