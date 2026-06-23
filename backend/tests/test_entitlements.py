"""Server-side entitlement enforcement: live (production) requires Pro."""

from fastapi.testclient import TestClient

from app.core.entitlements import (
    allowed_environments,
    effective_environment,
    has_live_access,
)

# ─── unit ───────────────────────────────────────────────────────────


def test_has_live_access_reads_pla_claim():
    assert has_live_access({"pla": "u:pro"}) is True
    assert has_live_access({"pla": "u:free"}) is False
    assert has_live_access({}) is False


def test_has_live_access_handles_multivalue_pla():
    assert has_live_access({"pla": "u:pro,o:team"}) is True


def test_allowed_environments():
    assert allowed_environments({}) == {"sandbox"}
    assert allowed_environments({"pla": "u:pro"}) == {"sandbox", "production"}


def test_effective_environment_clamps_for_free_user():
    assert effective_environment("production", {}) == "sandbox"
    assert effective_environment("production", {"pla": "u:pro"}) == "production"
    assert effective_environment("sandbox", {"pla": "u:pro"}) == "sandbox"
    assert effective_environment(None, {}) == "sandbox"


# ─── settings enforcement ───────────────────────────────────────────


def test_free_user_cannot_switch_to_live(client: TestClient, user_factory):
    user_factory(teller_environment="sandbox")
    resp = client.put("/api/settings", json={"teller_environment": "production"})
    assert resp.status_code == 403


def test_pro_user_can_switch_to_live(client: TestClient, user_factory, auth_claims):
    auth_claims["pla"] = "u:pro"
    user_factory(teller_environment="sandbox")
    resp = client.put("/api/settings", json={"teller_environment": "production"})
    assert resp.status_code == 200


def test_downgraded_user_settings_fall_back_to_sandbox(client: TestClient, user_factory):
    # Stored production (subscribed earlier) but no Pro entitlement now.
    user_factory(teller_environment="production")
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    assert resp.json()["teller_environment"] == "sandbox"


# ─── data-access enforcement ────────────────────────────────────────


def test_downgraded_user_sees_only_sandbox_accounts(
    client: TestClient, user_factory, enrollment_factory, account_factory
):
    user_factory(teller_environment="production")  # stale active env, no Pro
    sand = enrollment_factory(id="enr_sand", environment="sandbox")
    prod = enrollment_factory(id="enr_prod", environment="production")
    account_factory(sand, id="acc_sand")
    account_factory(prod, id="acc_prod")

    ids = [a["id"] for a in client.get("/api/teller/accounts").json()]
    assert ids == ["acc_sand"]


def test_downgraded_user_cannot_reach_production_account(
    client: TestClient, user_factory, enrollment_factory, account_factory
):
    user_factory(teller_environment="production")
    prod = enrollment_factory(id="enr_prod", environment="production")
    account_factory(prod, id="acc_prod", with_balance=True)

    # authorize_account now filters by effective env -> 404 for a clamped user.
    assert client.get("/api/teller/accounts/acc_prod/balances").status_code == 404


def test_free_user_cannot_create_live_enrollment(client: TestClient, user_factory):
    user_factory(teller_environment="production")  # stale; not entitled
    resp = client.post(
        "/api/connections",
        json={
            "enrollment_id": "enr_x",
            "access_token": "tok",
            "institution_id": "inst_1",
            "institution_name": "Bank",
        },
    )
    assert resp.status_code == 403


def test_pro_user_can_create_live_enrollment(client: TestClient, user_factory, auth_claims):
    auth_claims["pla"] = "u:pro"
    user_factory(teller_environment="production")
    resp = client.post(
        "/api/connections",
        json={
            "enrollment_id": "enr_x",
            "access_token": "tok",
            "institution_id": "inst_1",
            "institution_name": "Bank",
        },
    )
    assert resp.status_code == 201
