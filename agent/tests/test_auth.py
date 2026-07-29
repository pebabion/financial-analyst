"""Auth handler tests: Clerk verification boundary and the owner
metadata/filter contract that scopes all thread access."""

import types
from unittest.mock import MagicMock

import pytest
from langgraph_sdk.auth import Auth

import agent_graph.auth as auth_module
from agent_graph.auth import (
    RUN_PERMISSION,
    add_owner,
    authenticate,
    authorize_run,
    verify_clerk_token,
)
from agent_graph.entitlements import PRO_PLAN
from tests.conftest import TEST_USER_ID


@pytest.fixture
def clerk_claims(monkeypatch):
    """Replace the Clerk signature check; tests control the verified claims.

    Defaults to Pro, since chat now requires it — mutate ``claims["pla"]``
    to run a test as a free user.
    """
    claims = {"sub": TEST_USER_ID, "pla": PRO_PLAN}
    monkeypatch.setattr(auth_module, "verify_clerk_token", lambda headers: claims)
    return claims


@pytest.fixture(autouse=True)
def test_app_engine(monkeypatch, test_db_url):
    """Point the agent's app-DB engine at the test database."""
    from sqlalchemy import create_engine

    import agent_graph.db as db_module

    engine = create_engine(test_db_url)
    monkeypatch.setattr(db_module, "_APP_ENGINE", engine)
    yield
    engine.dispose()


def _clerk_state(*, signed_in: bool, payload: dict | None = None, reason: str = "token-invalid"):
    return types.SimpleNamespace(is_signed_in=signed_in, payload=payload, reason=reason)


class TestVerifyClerkToken:
    """azp policy: browser-equivalent semantics enforced by azp_permitted, not
    the SDK — native mobile tokens carry no azp and must still verify."""

    HEADERS = {b"authorization": b"Bearer tok"}

    def test_sdk_is_not_given_authorized_parties(self, monkeypatch):
        captured: dict = {}

        def fake(req, opts):
            captured["opts"] = opts
            return _clerk_state(signed_in=True, payload={"sub": "u1"})

        monkeypatch.setattr(auth_module._clerk, "authenticate_request", fake)
        verify_clerk_token(self.HEADERS)
        assert captured["opts"].authorized_parties is None

    def test_accepts_native_token_without_azp(self, monkeypatch):
        monkeypatch.setattr(
            auth_module._clerk,
            "authenticate_request",
            lambda req, opts: _clerk_state(signed_in=True, payload={"sub": "u1"}),
        )
        assert verify_clerk_token(self.HEADERS)["sub"] == "u1"

    def test_accepts_token_with_authorized_azp(self, monkeypatch):
        azp = auth_module.settings.CLERK_AUTHORIZED_PARTIES[0]
        monkeypatch.setattr(
            auth_module._clerk,
            "authenticate_request",
            lambda req, opts: _clerk_state(signed_in=True, payload={"sub": "u1", "azp": azp}),
        )
        assert verify_clerk_token(self.HEADERS)["sub"] == "u1"

    def test_rejects_token_with_unauthorized_azp(self, monkeypatch):
        monkeypatch.setattr(
            auth_module._clerk,
            "authenticate_request",
            lambda req, opts: _clerk_state(
                signed_in=True, payload={"sub": "u1", "azp": "https://evil.example"}
            ),
        )
        with pytest.raises(Auth.exceptions.HTTPException) as exc:
            verify_clerk_token(self.HEADERS)
        assert exc.value.status_code == 401


class TestAuthenticate:
    HEADERS = {b"authorization": b"Bearer tok"}

    async def test_returns_identity(self, clerk_claims):
        user = await authenticate(self.HEADERS)
        assert user["identity"] == TEST_USER_ID
        assert user["is_authenticated"] is True
        assert user["permissions"] == [RUN_PERMISSION]

    async def test_missing_header_is_401(self):
        with pytest.raises(Auth.exceptions.HTTPException) as exc:
            await authenticate({})
        assert exc.value.status_code == 401


class TestChatEntitlement:
    """Authentication carries the plan gate into run authorization.

    Free users remain authenticated so owner-scoped history stays readable;
    they simply lack the permission required to start an expensive run.
    """

    HEADERS = {b"authorization": b"Bearer tok"}

    async def test_pro_user_gets_run_permission(self, clerk_claims):
        clerk_claims["pla"] = PRO_PLAN
        assert (await authenticate(self.HEADERS))["permissions"] == [RUN_PERMISSION]

    @pytest.mark.parametrize("pla", ["", "u:free", "o:team"], ids=["empty", "free", "other-plan"])
    async def test_user_without_pro_can_read_but_cannot_run(self, clerk_claims, pla):
        clerk_claims["pla"] = pla
        user = await authenticate(self.HEADERS)
        assert user["identity"] == TEST_USER_ID
        assert user["permissions"] == []

    async def test_missing_plan_claim_has_no_run_permission(self, monkeypatch):
        monkeypatch.setattr(
            auth_module, "verify_clerk_token", lambda headers: {"sub": TEST_USER_ID}
        )
        assert (await authenticate(self.HEADERS))["permissions"] == []

    async def test_gate_runs_after_signature_verification(self, monkeypatch):
        """An invalid token must 401, never 403 — we must not leak that a
        capability exists to someone who is not authenticated at all."""

        def reject(headers):
            raise Auth.exceptions.HTTPException(status_code=401, detail="Invalid token")

        monkeypatch.setattr(auth_module, "verify_clerk_token", reject)

        with pytest.raises(Auth.exceptions.HTTPException) as exc:
            await authenticate(self.HEADERS)

        assert exc.value.status_code == 401


class TestAddOwner:
    async def test_stamps_owner_metadata_and_returns_filter(self):
        class _User:
            identity = TEST_USER_ID

        ctx = Auth.types.AuthContext(
            permissions=[], user=_User(), resource="threads", action="create"
        )
        value: dict = {}
        filters = await add_owner(ctx, value)
        assert value["metadata"]["owner"] == TEST_USER_ID
        assert filters == {"owner": TEST_USER_ID}

    async def test_search_returns_filter_without_touching_the_query(self):
        """On search, value["metadata"] is the client's query — stamping into
        it hides resources created before a metadata key existed (the #70
        class of bug)."""

        class _User:
            identity = TEST_USER_ID

        ctx = Auth.types.AuthContext(
            permissions=[], user=_User(), resource="threads", action="search"
        )
        value: dict = {"metadata": {}, "limit": 30}
        filters = await add_owner(ctx, value)
        assert value == {"metadata": {}, "limit": 30}  # untouched
        assert filters == {"owner": TEST_USER_ID}

    async def test_read_and_delete_do_not_mutate_value(self):
        class _User:
            identity = TEST_USER_ID

        for action in ("read", "delete"):
            ctx = Auth.types.AuthContext(
                permissions=[], user=_User(), resource="threads", action=action
            )
            value: dict = {"thread_id": "t1"}
            filters = await add_owner(ctx, value)
            assert value == {"thread_id": "t1"}
            assert filters == {"owner": TEST_USER_ID}

    async def test_preserves_existing_metadata(self):
        class _User:
            identity = TEST_USER_ID

        ctx = Auth.types.AuthContext(
            permissions=[], user=_User(), resource="threads", action="create"
        )
        value = {"metadata": {"graph_id": "finance"}}
        await add_owner(ctx, value)
        assert value["metadata"] == {"graph_id": "finance", "owner": TEST_USER_ID}


class TestAuthorizeRun:
    """Starting a run requires both Pro and a linked bank."""

    @staticmethod
    def _ctx(user_id=TEST_USER_ID, permissions=None, resource="threads"):
        class _User:
            identity = user_id

        return Auth.types.AuthContext(
            permissions=[RUN_PERMISSION] if permissions is None else permissions,
            user=_User(),
            resource=resource,
            action="create_run" if resource == "threads" else "create",
        )

    async def test_free_user_is_refused_before_the_bank_lookup(self, monkeypatch):
        bank_lookup = MagicMock()
        monkeypatch.setattr(auth_module, "has_active_enrollment", bank_lookup)

        with pytest.raises(Auth.exceptions.HTTPException) as exc:
            await authorize_run(self._ctx(permissions=[]), {})

        assert exc.value.status_code == 403
        assert "pro_required" in exc.value.detail
        bank_lookup.assert_not_called()

    async def test_run_is_allowed_with_a_linked_bank(self, monkeypatch):
        monkeypatch.setattr(auth_module, "has_active_enrollment", lambda _id: True)
        assert await authorize_run(self._ctx(), {}) == {"owner": TEST_USER_ID}

    async def test_run_is_refused_without_one(self, monkeypatch):
        monkeypatch.setattr(auth_module, "has_active_enrollment", lambda _id: False)

        with pytest.raises(Auth.exceptions.HTTPException) as exc:
            await authorize_run(self._ctx(), {})

        assert exc.value.status_code == 403
        assert "bank_required" in exc.value.detail

    async def test_the_refusal_is_distinguishable_from_the_paywall(self, monkeypatch):
        """The client shows "link a bank", not "upgrade" — different actions."""
        monkeypatch.setattr(auth_module, "has_active_enrollment", lambda _id: False)

        with pytest.raises(Auth.exceptions.HTTPException) as exc:
            await authorize_run(self._ctx(), {})

        assert "pro_required" not in exc.value.detail

    async def test_it_still_stamps_owner_metadata(self, monkeypatch):
        """REGRESSION GUARD. LangGraph calls only the *most specific* matching
        handler, so registering this one takes create_run away from add_owner.
        If it stops re-applying it, runs are created unowned and leak out of
        every owner-scoped query."""
        monkeypatch.setattr(auth_module, "has_active_enrollment", lambda _id: True)
        value: dict = {}

        filters = await authorize_run(self._ctx(), value)

        assert value["metadata"]["owner"] == TEST_USER_ID
        assert filters == {"owner": TEST_USER_ID}

    async def test_cron_creation_has_the_same_cost_guards(self, monkeypatch):
        monkeypatch.setattr(auth_module, "has_active_enrollment", lambda _id: True)
        value: dict = {}

        assert await authorize_run(self._ctx(resource="crons"), value) == {"owner": TEST_USER_ID}
        assert value["metadata"]["owner"] == TEST_USER_ID

    async def test_it_checks_the_verified_identity_not_the_payload(self, monkeypatch):
        """The user id must come from ctx (platform-verified), never from
        client-supplied values, or one user could borrow another's access."""
        seen = []
        monkeypatch.setattr(
            auth_module, "has_active_enrollment", lambda uid: seen.append(uid) or True
        )

        await authorize_run(self._ctx("user_real"), {"metadata": {"owner": "user_attacker"}})

        assert seen == ["user_real"]
