import pytest
from fastapi import HTTPException

from app.core.auth import get_current_user_id


class FakeRequest:
    def __init__(self, auth_header: str | None = None):
        self.headers = {}
        if auth_header is not None:
            self.headers["Authorization"] = auth_header


def test_get_current_user_id_valid_token() -> None:
    request = FakeRequest("Bearer test-token-123")
    result = get_current_user_id(request)
    assert result == "test-token-123"


def test_get_current_user_id_missing_header() -> None:
    request = FakeRequest()
    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(request)
    assert exc_info.value.status_code == 401


def test_get_current_user_id_invalid_scheme() -> None:
    request = FakeRequest("Basic abc123")
    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(request)
    assert exc_info.value.status_code == 401
