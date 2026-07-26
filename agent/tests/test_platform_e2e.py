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


def _client(user: str, plan: str = "pro") -> httpx.Client:
    return httpx.Client(
        base_url=BASE,
        headers={"Authorization": f"Bearer e2e-{user}:{plan}"},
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


@pytest.fixture
def free_user():
    """Authenticated, but with no active Pro plan or trial."""
    with _client(f"user_free_{uuid.uuid4().hex[:8]}", plan="free") as c:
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

    def test_create_stamps_owner(self, user_a):
        created = user_a.post("/threads", json={}).json()
        assert created["metadata"].get("owner", "").startswith("user_a_")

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


class TestChatEntitlement:
    """Expired users keep history access but cannot incur new model spend."""

    def test_free_user_can_create_read_search_and_delete_a_thread(self, free_user):
        created = free_user.post("/threads", json={})
        assert created.status_code in (200, 201)
        tid = created.json()["thread_id"]

        assert free_user.get(f"/threads/{tid}").status_code == 200
        assert tid in [t["thread_id"] for t in _search(free_user)]
        assert free_user.delete(f"/threads/{tid}").status_code in (200, 204)

    def test_free_user_cannot_start_a_run(self, free_user):
        """The expensive one: rejection must land before any model call."""
        resp = free_user.post(
            "/runs",
            json={
                "assistant_id": "finance",
                "input": {"messages": [{"role": "user", "content": "hi"}]},
            },
        )
        assert resp.status_code == 403

    def test_the_refusal_names_the_reason(self, free_user):
        """The client renders an upgrade prompt off this, not a generic error."""
        resp = free_user.post(
            "/runs",
            json={
                "assistant_id": "finance",
                "input": {"messages": [{"role": "user", "content": "hi"}]},
            },
        )
        assert "pro_required" in resp.text

    def test_free_user_cannot_create_a_scheduled_run(self, free_user):
        resp = free_user.post(
            "/runs/crons",
            json={
                "assistant_id": "finance",
                "schedule": "0 9 * * *",
                "input": {"messages": [{"role": "user", "content": "daily summary"}]},
            },
        )
        assert resp.status_code == 403
        assert "pro_required" in resp.text

    def test_pro_user_is_unaffected(self, user_a):
        assert user_a.post("/threads", json={}).status_code in (200, 201)


class TestLinkedBankRequirement:
    """A Pro user with no bank linked may browse, but may not spend money.

    These e2e users have no rows in the app database, so they stand in for
    exactly that case.
    """

    def test_pro_user_without_a_bank_cannot_start_a_run(self, user_a):
        resp = user_a.post(
            "/runs",
            json={
                "assistant_id": "finance",
                "input": {"messages": [{"role": "user", "content": "hi"}]},
            },
        )
        assert resp.status_code == 403
        assert "bank_required" in resp.text

    def test_the_cheap_operations_stay_open(self, user_a):
        """Reading and listing cost nothing, so losing your last bank must not
        also lose you your history."""
        created = user_a.post("/threads", json={})
        assert created.status_code in (200, 201)
        tid = created.json()["thread_id"]

        assert user_a.get(f"/threads/{tid}").status_code == 200
        assert user_a.post("/threads/search", json={}).status_code == 200

    def test_a_run_denial_still_leaves_the_thread_owned(self, user_a, user_b):
        """The run handler replaces the global owner-stamping one, so a thread
        used for a denied run must still be invisible to everyone else."""
        tid = user_a.post("/threads", json={}).json()["thread_id"]
        user_a.post(
            "/runs",
            json={"assistant_id": "finance", "input": {"messages": []}, "thread_id": tid},
        )

        assert user_b.get(f"/threads/{tid}").status_code == 404
