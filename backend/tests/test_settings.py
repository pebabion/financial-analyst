from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User
from tests.conftest import TEST_USER_ID


def test_get_settings_defaults_sandbox_without_user(client: TestClient):
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    assert resp.json()["teller_environment"] == "sandbox"


def test_get_settings_returns_user_environment(client: TestClient, user_factory, auth_claims):
    auth_claims["pla"] = "u:pro"
    user_factory(teller_environment="production")
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    assert resp.json()["teller_environment"] == "production"


def test_update_settings_persists(client: TestClient, user_factory, auth_claims, db: Session):
    auth_claims["pla"] = "u:pro"
    user_factory(teller_environment="sandbox")
    resp = client.put("/api/settings", json={"teller_environment": "production"})
    assert resp.status_code == 200
    assert resp.json()["teller_environment"] == "production"

    db.expire_all()
    assert db.get(User, TEST_USER_ID).teller_environment == "production"


def test_update_settings_without_user_is_noop(client: TestClient, auth_claims, db: Session):
    auth_claims["pla"] = "u:pro"
    resp = client.put("/api/settings", json={"teller_environment": "production"})
    assert resp.status_code == 200
    assert resp.json()["teller_environment"] == "production"
    assert db.get(User, TEST_USER_ID) is None


def test_update_settings_to_sandbox_allowed_for_free(client: TestClient, user_factory, db: Session):
    user_factory(teller_environment="sandbox")
    resp = client.put("/api/settings", json={"teller_environment": "sandbox"})
    assert resp.status_code == 200
    assert resp.json()["teller_environment"] == "sandbox"


def test_update_settings_rejects_invalid_environment(client: TestClient):
    resp = client.put("/api/settings", json={"teller_environment": "bogus"})
    assert resp.status_code == 422
