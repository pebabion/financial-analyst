"""Tests for the worker monitoring/control API (app/api/worker.py).

Redis is faked at the `_get_redis` seam so no real Redis/ARQ is needed.
"""

import pickle

import pytest
from arq.constants import default_queue_name, health_check_key_suffix, result_key_prefix
from fastapi.testclient import TestClient

HEALTH_KEY = default_queue_name + health_check_key_suffix


class FakeRedis:
    def __init__(self, store=None, queue=None, job=None):
        self.store = dict(store or {})
        self.queue = list(queue or [])
        self.job = job

    async def get(self, key):
        return self.store.get(key)

    async def scan_iter(self, match=None):
        prefix = (match or "").rstrip("*")
        for key in list(self.store):
            ks = key.decode() if isinstance(key, bytes) else key
            if ks.startswith(prefix):
                yield key

    async def lrange(self, key, start, end):
        return list(self.queue)

    async def enqueue_job(self, name):
        return self.job

    async def aclose(self):
        pass


@pytest.fixture
def use_redis(monkeypatch):
    def _install(fake: FakeRedis) -> FakeRedis:
        async def _get_redis():
            return fake

        monkeypatch.setattr("app.api.worker._get_redis", _get_redis)
        return fake

    return _install


class _Job:
    job_id = "job_123"


def test_health_offline_when_no_key(client: TestClient, use_redis):
    use_redis(FakeRedis())
    resp = client.get("/api/worker/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "offline"


def test_health_online_parses_heartbeat(client: TestClient, use_redis):
    use_redis(
        FakeRedis(
            store={
                HEALTH_KEY: b"Mar-13 15:30:00 j_complete=5 j_failed=1 "
                b"j_retried=0 j_ongoing=0 queued=2"
            }
        )
    )
    resp = client.get("/api/worker/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "online"
    assert body["last_heartbeat"] == "Mar-13 15:30:00"
    assert body["jobs_complete"] == 5
    assert body["jobs_failed"] == 1
    assert body["queued"] == 2


def test_list_jobs_returns_results_and_queued(client: TestClient, use_redis):
    result = pickle.dumps(
        {
            "id": "abc",
            "f": "sync_teller_job",
            "s": True,
            "et": 1_700_000_000_000,
            "st": 1_700_000_001_000,
            "ft": 1_700_000_002_000,
        }
    )
    queued = pickle.dumps({"id": "q1", "f": "sync_teller_job", "et": 1_700_000_003_000})
    use_redis(
        FakeRedis(
            store={f"{result_key_prefix}abc": result, f"{result_key_prefix}junk": b"not-pickle"},
            queue=[queued, b"not-pickle"],
        )
    )
    resp = client.get("/api/worker/jobs")
    assert resp.status_code == 200
    jobs = resp.json()
    # junk entries are skipped; one completed + one queued remain.
    statuses = sorted(str(j["success"]) for j in jobs)
    assert statuses == ["True", "queued"]


def test_trigger_sync_enqueues(client: TestClient, use_redis):
    use_redis(FakeRedis(job=_Job()))
    resp = client.post("/api/worker/sync")
    assert resp.status_code == 200
    assert resp.json() == {"job_id": "job_123", "status": "queued"}


def test_trigger_sync_conflict_when_already_queued(client: TestClient, use_redis):
    use_redis(FakeRedis(job=None))
    resp = client.post("/api/worker/sync")
    assert resp.status_code == 409
