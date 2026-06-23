"""Environment-partitioning: a user only sees data for their active environment."""

from fastapi.testclient import TestClient


def _ids(resp):
    return [a["id"] for a in resp.json()]


def test_connections_filtered_by_active_environment(
    client: TestClient, user_factory, enrollment_factory, auth_claims
):
    auth_claims["pla"] = "u:pro"  # production access requires Pro
    user_factory(teller_environment="production")
    enrollment_factory(id="enr_sand", environment="sandbox", institution_name="Sandbox Bank")
    enrollment_factory(id="enr_prod", environment="production", institution_name="Prod Bank")

    resp = client.get("/api/connections")
    assert resp.status_code == 200
    assert [e["institution_name"] for e in resp.json()] == ["Prod Bank"]


def test_accounts_filtered_by_active_environment(
    client: TestClient, user_factory, enrollment_factory, account_factory
):
    user_factory(teller_environment="sandbox")
    sand = enrollment_factory(id="enr_sand", environment="sandbox")
    prod = enrollment_factory(id="enr_prod", environment="production")
    account_factory(sand, id="acc_sand")
    account_factory(prod, id="acc_prod")

    assert _ids(client.get("/api/teller/accounts")) == ["acc_sand"]


def test_accounts_default_to_sandbox_without_user(
    client: TestClient, enrollment_factory, account_factory
):
    sand = enrollment_factory(id="enr_sand", environment="sandbox")
    prod = enrollment_factory(id="enr_prod", environment="production")
    account_factory(sand, id="acc_sand")
    account_factory(prod, id="acc_prod")

    # No users row -> active env falls back to "sandbox".
    assert _ids(client.get("/api/teller/accounts")) == ["acc_sand"]


def test_switching_environment_changes_visible_accounts(
    client: TestClient, user_factory, enrollment_factory, account_factory, auth_claims
):
    auth_claims["pla"] = "u:pro"  # switching to / viewing production requires Pro
    user_factory(teller_environment="sandbox")
    sand = enrollment_factory(id="enr_sand", environment="sandbox")
    prod = enrollment_factory(id="enr_prod", environment="production")
    account_factory(sand, id="acc_sand")
    account_factory(prod, id="acc_prod")

    assert _ids(client.get("/api/teller/accounts")) == ["acc_sand"]

    client.put("/api/settings", json={"teller_environment": "production"})
    assert _ids(client.get("/api/teller/accounts")) == ["acc_prod"]
