"""Platform-level e2e: the REAL LangGraph server + auth middleware.

Runs against `langgraph dev --config langgraph.e2e.json` (stub authenticator,
REAL resource-authorization handlers). Guarded by RUN_PLATFORM_E2E=1 — the CI
job boots the server first (see .github/workflows/ci.yml, Agent Platform E2E);
plain `pytest` skips these.

This is the layer that unit tests can't cover: handler behavior composed with
the platform's filtering. The thread-search regression (#70 — search silently
narrowed by stamped metadata, hiding pre-existing threads) lived exactly here.
"""

import os
import uuid

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_PLATFORM_E2E") != "1",
    reason="needs a running langgraph dev server (RUN_PLATFORM_E2E=1)",
)

BASE = os.environ.get("PLATFORM_E2E_URL", "http://localhost:2024")


def _client(user: str, environment: str = "sandbox") -> httpx.Client:
    return httpx.Client(
        base_url=BASE,
        headers={"Authorization": f"Bearer e2e-{user}:{environment}"},
        timeout=30,
    )


@pytest.fixture
def user_a():
    with _client(f"user_a_{uuid.uuid4().hex[:8]}") as c:
        yield c


@pytest.fixture
def user_b():
    with _client(f"user_b_{uuid.uuid4().hex[:8]}") as c:
        yield c


def _search(client: httpx.Client, payload: dict | None = None) -> list[dict]:
    resp = client.post("/threads/search", json=payload or {})
    resp.raise_for_status()
    return resp.json()


class TestThreadLifecycle:
    def test_created_thread_is_visible_in_search(self, user_a):
        """The #70 regression: a thread the user just created MUST come back
        from an unfiltered search — auth handlers may scope by owner but must
        never mutate the search query itself."""
        created = user_a.post("/threads", json={}).json()
        thread_ids = [t["thread_id"] for t in _search(user_a)]
        assert created["thread_id"] in thread_ids

    def test_search_with_explicit_empty_metadata_matches(self, user_a):
        created = user_a.post("/threads", json={}).json()
        thread_ids = [t["thread_id"] for t in _search(user_a, {"metadata": {}, "limit": 50})]
        assert created["thread_id"] in thread_ids

    def test_create_stamps_owner_and_environment(self, user_a):
        created = user_a.post("/threads", json={}).json()
        assert created["metadata"].get("owner", "").startswith("user_a_")
        assert created["metadata"].get("environment") == "sandbox"

    def test_threads_are_owner_isolated(self, user_a, user_b):
        created = user_a.post("/threads", json={}).json()
        tid = created["thread_id"]

        assert tid not in [t["thread_id"] for t in _search(user_b)]
        assert user_b.get(f"/threads/{tid}").status_code == 404
        assert user_b.delete(f"/threads/{tid}").status_code == 404
        # And the owner still sees it after the failed cross-user delete.
        assert tid in [t["thread_id"] for t in _search(user_a)]

    def test_owner_can_delete_own_thread(self, user_a):
        tid = user_a.post("/threads", json={}).json()["thread_id"]
        assert user_a.delete(f"/threads/{tid}").status_code in (200, 204)
        assert tid not in [t["thread_id"] for t in _search(user_a)]

    def test_unauthenticated_requests_are_rejected(self):
        with httpx.Client(base_url=BASE, timeout=30) as anon:
            assert anon.post("/threads/search", json={}).status_code in (401, 403)


class TestEnvironmentScoping:
    """The frontend filters the thread list with metadata {environment: env}.
    Environment is a VIEW filter, never an access boundary (owner is)."""

    def test_env_filter_partitions_one_users_threads(self):
        user = f"user_env_{uuid.uuid4().hex[:8]}"
        with _client(user, "sandbox") as demo, _client(user, "production") as live:
            demo_tid = demo.post("/threads", json={}).json()["thread_id"]
            live_tid = live.post("/threads", json={}).json()["thread_id"]

            demo_list = [
                t["thread_id"] for t in _search(demo, {"metadata": {"environment": "sandbox"}})
            ]
            live_list = [
                t["thread_id"] for t in _search(live, {"metadata": {"environment": "production"}})
            ]
            assert demo_tid in demo_list and live_tid not in demo_list
            assert live_tid in live_list and demo_tid not in live_list

            # Unfiltered search still shows both — env never hides data outright.
            all_ids = [t["thread_id"] for t in _search(demo)]
            assert demo_tid in all_ids and live_tid in all_ids

    def test_legacy_threads_without_environment(self):
        """Threads created before the environment stamp existed (the #70
        lesson): invisible to an env-filtered list until backfilled, but NEVER
        lost — unfiltered search always returns them."""
        user = f"user_legacy_{uuid.uuid4().hex[:8]}"
        with _client(user, "") as legacy, _client(user, "sandbox") as current:
            legacy_tid = legacy.post("/threads", json={}).json()["thread_id"]
            assert "environment" not in legacy.get(f"/threads/{legacy_tid}").json()["metadata"]

            filtered = [
                t["thread_id"] for t in _search(current, {"metadata": {"environment": "sandbox"}})
            ]
            assert legacy_tid not in filtered  # why prod needs the backfill

            unfiltered = [t["thread_id"] for t in _search(current)]
            assert legacy_tid in unfiltered  # data is never lost
