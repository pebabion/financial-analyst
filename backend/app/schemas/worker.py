from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class WorkerStatus(StrEnum):
    online = "online"
    offline = "offline"


class WorkerHealthResponse(BaseModel):
    status: WorkerStatus
    last_heartbeat: str | None = None
    jobs_complete: int = 0
    jobs_failed: int = 0
    jobs_retried: int = 0
    jobs_ongoing: int = 0
    queued: int = 0


class JobResponse(BaseModel):
    job_id: str
    function: str
    success: bool | Literal["queued"] | None
    enqueue_time: datetime | None
    start_time: datetime | None
    finish_time: datetime | None


class TriggerSyncResponse(BaseModel):
    job_id: str
    status: Literal["queued"]
