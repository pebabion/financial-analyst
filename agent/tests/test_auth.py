"""Auth handler tests: Clerk verification boundary, environment resolution,
and the owner metadata/filter contract that scopes all thread access."""

import types

import pytest
from langgraph_sdk.auth import Auth

import agent_graph.auth as auth_module
from agent_graph.auth import add_owner, authenticate, effective_environment, verify_clerk_token
from tests.conftest import TEST_USER_ID


@pytest.fixture
def clerk_claims(monkeypatch):
    """Replace the Clerk signature check; tests control the verified claims."""
    claims = {"sub": TEST_USER_ID, "pla": ""}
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


class TestEntitlements:
    def test_everyone_gets_sandbox(self):
        assert effective_environment(None, {}) == "sandbox"
        assert effective_environment("sandbox", {}) == "sandbox"

    def test_live_requires_pro(self):
        assert effective_environment("production", {}) == "sandbox"
        assert effective_environment("production", {"pla": "u:pro"}) == "production"

    def test_multiple_plans(self):
        assert effective_environment("production", {"pla": "u:free,u:pro"}) == "production"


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
    async def test_returns_identity_and_environment(self, clerk_claims, seed_user):
        seed_user(TEST_USER_ID, teller_environment="sandbox")
        user = await authenticate({b"authorization": b"Bearer tok"})
        assert user["identity"] == TEST_USER_ID
        assert user["environment"] == "sandbox"
        assert user["is_authenticated"] is True

    async def test_clamps_live_environment_without_pro(self, clerk_claims, seed_user):
        seed_user(TEST_USER_ID, teller_environment="production")
        user = await authenticate({b"authorization": b"Bearer tok"})
        assert user["environment"] == "sandbox"

    async def test_live_environment_with_pro_plan(self, clerk_claims, seed_user):
        clerk_claims["pla"] = "u:pro"
        seed_user(TEST_USER_ID, teller_environment="production")
        user = await authenticate({b"authorization": b"Bearer tok"})
        assert user["environment"] == "production"

    async def test_unknown_user_defaults_to_sandbox(self, clerk_claims):
        user = await authenticate({b"authorization": b"Bearer tok"})
        assert user["environment"] == "sandbox"

    async def test_missing_header_is_401(self):
        with pytest.raises(Auth.exceptions.HTTPException) as exc:
            await authenticate({})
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
        it hides resources created before a metadata key existed (the bug that
        made threads/search return 0 results after environment stamping)."""

        class _User:
            identity = TEST_USER_ID
            environment = "sandbox"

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
            environment = "sandbox"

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
