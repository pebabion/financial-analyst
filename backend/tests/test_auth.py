import base64
import json

import pytest
from fastapi import HTTPException

from app.core.auth import get_current_user_id


def _make_jwt(payload: dict) -> str:
    """Create a fake JWT with the given payload (no signature verification)."""
    header = base64.urlsafe_b64encode(json.dumps({"alg": "RS256"}).encode()).rstrip(b"=")
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=")
    sig = base64.urlsafe_b64encode(b"fakesig").rstrip(b"=")
    return f"{header.decode()}.{body.decode()}.{sig.decode()}"


class FakeRequest:
    def __init__(self, auth_header: str | None = None):
        self.headers = {}
        if auth_header is not None:
            self.headers["Authorization"] = auth_header


def test_extracts_sub_from_jwt():
    token = _make_jwt({"sub": "user_abc123", "iss": "clerk"})
    request = FakeRequest(f"Bearer {token}")
    assert get_current_user_id(request) == "user_abc123"


def test_missing_header():
    request = FakeRequest()
    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(request)
    assert exc_info.value.status_code == 401


def test_invalid_scheme():
    request = FakeRequest("Basic abc123")
    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(request)
    assert exc_info.value.status_code == 401


def test_malformed_token():
    request = FakeRequest("Bearer not-a-jwt")
    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(request)
    assert exc_info.value.status_code == 401


def test_missing_sub_claim():
    token = _make_jwt({"iss": "clerk"})
    request = FakeRequest(f"Bearer {token}")
    with pytest.raises(HTTPException) as exc_info:
        get_current_user_id(request)
    assert exc_info.value.status_code == 401
