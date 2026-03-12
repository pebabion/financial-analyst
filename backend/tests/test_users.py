from fastapi.testclient import TestClient


def test_get_current_user(client: TestClient) -> None:
    response = client.get("/api/users/me")
    assert response.status_code == 200
    data = response.json()
    assert "id" in data
    assert "email" in data
