"""Tests for Clerk request verification (app/core/auth.py).

`authenticate_request` (network + signature verification) is mocked; these
tests assert how its result is translated into a user id / 401.
"""

import types

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core import auth
from app.core.config import settings


def _request(headers: dict[str, str] | None = None) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/resource",
        "raw_path": b"/api/resource",
        "query_string": b"",
        "headers": raw,
        "scheme": "http",
        "server": ("testserver", 80),
    }
    return Request(scope)


def _state(*, signed_in: bool, payload: dict | None = None, reason: str = "token-invalid"):
    return types.SimpleNamespace(is_signed_in=signed_in, payload=payload, reason=reason)


def test_returns_sub_for_valid_token(monkeypatch):
    monkeypatch.setattr(
        auth._clerk,
        "authenticate_request",
        lambda req, opts: _state(signed_in=True, payload={"sub": "user_abc", "pla": "u:pro"}),
    )
    assert auth.get_current_user_id(_request({"Authorization": "Bearer x"})) == "user_abc"


def test_rejects_unauthenticated_request(monkeypatch):
    monkeypatch.setattr(
        auth._clerk, "authenticate_request", lambda req, opts: _state(signed_in=False)
    )
    with pytest.raises(HTTPException) as exc:
        auth.get_current_user_id(_request())
    assert exc.value.status_code == 401


def test_rejects_when_sub_claim_missing(monkeypatch):
    monkeypatch.setattr(
        auth._clerk, "authenticate_request", lambda req, opts: _state(signed_in=True, payload={})
    )
    with pytest.raises(HTTPException) as exc:
        auth.get_current_user_id(_request({"Authorization": "Bearer x"}))
    assert exc.value.status_code == 401


def test_forwards_bearer_token_without_sdk_azp_check(monkeypatch):
    """The SDK must not get authorized_parties — its built-in check rejects
    azp-less native tokens; the azp policy is enforced by azp_permitted."""
    captured: dict = {}

    def fake(req, opts):
        captured["opts"] = opts
        captured["authorization"] = req.headers.get("authorization")
        return _state(signed_in=True, payload={"sub": "u1"})

    monkeypatch.setattr(auth._clerk, "authenticate_request", fake)
    auth.get_current_user_id(_request({"Authorization": "Bearer tok123"}))

    assert captured["opts"].authorized_parties is None
    assert captured["authorization"] == "Bearer tok123"


def test_accepts_token_with_authorized_azp(monkeypatch):
    azp = settings.CLERK_AUTHORIZED_PARTIES[0]
    monkeypatch.setattr(
        auth._clerk,
        "authenticate_request",
        lambda req, opts: _state(signed_in=True, payload={"sub": "u1", "azp": azp}),
    )
    assert auth.get_current_user_id(_request({"Authorization": "Bearer x"})) == "u1"


def test_accepts_native_token_without_azp(monkeypatch):
    """Tokens minted by Clerk's native mobile SDKs carry no azp claim."""
    monkeypatch.setattr(
        auth._clerk,
        "authenticate_request",
        lambda req, opts: _state(signed_in=True, payload={"sub": "u1"}),
    )
    assert auth.get_current_user_id(_request({"Authorization": "Bearer x"})) == "u1"


def test_rejects_token_with_unauthorized_azp(monkeypatch):
    monkeypatch.setattr(
        auth._clerk,
        "authenticate_request",
        lambda req, opts: _state(
            signed_in=True, payload={"sub": "u1", "azp": "https://evil.example"}
        ),
    )
    with pytest.raises(HTTPException) as exc:
        auth.get_current_user_id(_request({"Authorization": "Bearer x"}))
    assert exc.value.status_code == 401


def test_payload_is_cached_on_request_state(monkeypatch):
    calls = {"n": 0}

    def fake(req, opts):
        calls["n"] += 1
        return _state(signed_in=True, payload={"sub": "u1"})

    monkeypatch.setattr(auth._clerk, "authenticate_request", fake)
    request = _request({"Authorization": "Bearer x"})

    assert auth.verify_request(request)["sub"] == "u1"
    assert auth.get_current_user_id(request) == "u1"
    assert calls["n"] == 1  # second lookup served from request.state cache
