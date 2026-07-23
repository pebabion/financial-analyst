from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.banking import Enrollment
from tests.conftest import TEST_USER_ID


def _create_enrollment(db: Session, enrollment_id: str = "enr_test1", **kwargs):
    defaults = {
        "id": enrollment_id,
        "user_id": TEST_USER_ID,
        "institution_id": "inst_1",
        "institution_name": "Test Bank",
    }
    defaults.update(kwargs)
    enrollment = Enrollment(**defaults)
    db.add(enrollment)
    db.commit()
    return enrollment


def test_list_connections_empty(client: TestClient):
    resp = client.get("/api/connections")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_connections_after_create(client: TestClient, db: Session):
    _create_enrollment(db)
    resp = client.get("/api/connections")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["id"] == "enr_test1"
    assert data[0]["institution_name"] == "Test Bank"


def test_list_connections_excludes_other_users(client: TestClient, db: Session):
    _create_enrollment(db, user_id="other_user")
    resp = client.get("/api/connections")
    assert resp.status_code == 200
    assert resp.json() == []


def test_delete_connection(client: TestClient, db: Session):
    _create_enrollment(db)
    resp = client.delete("/api/connections/enr_test1")
    assert resp.status_code == 204

    # Should still appear in list but with disconnected_at set
    resp = client.get("/api/connections")
    data = resp.json()
    assert len(data) == 1
    assert data[0]["disconnected_at"] is not None


def test_delete_connection_not_found(client: TestClient):
    resp = client.delete("/api/connections/enr_nonexistent")
    assert resp.status_code == 404


def test_delete_connection_wrong_user(client: TestClient, db: Session):
    _create_enrollment(db, user_id="other_user")
    resp = client.delete("/api/connections/enr_test1")
    assert resp.status_code == 404
