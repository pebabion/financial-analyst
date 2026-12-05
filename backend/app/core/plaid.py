"""Plaid client construction and access-token encryption.

Clients are built per call so tests can swap them and so the environment is
always chosen explicitly: new links use ``PLAID_ENV``; an existing Item uses
the environment it was created in. There is no fallback from one
environment's secret to the other's.
"""

from typing import Literal, cast

import plaid
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from plaid.api import plaid_api

from app.core.config import settings

PlaidEnvironment = Literal["sandbox", "production"]

_HOSTS: dict[PlaidEnvironment, str] = {
    "sandbox": plaid.Environment.Sandbox,
    "production": plaid.Environment.Production,
}


class PlaidConfigurationError(RuntimeError):
    """A Plaid client or token cipher cannot be built safely."""


def link_environment() -> PlaidEnvironment:
    """The environment new links are created in."""
    value = settings.PLAID_ENV.strip().lower()
    if value not in _HOSTS:
        raise PlaidConfigurationError(f"Unsupported PLAID_ENV: {settings.PLAID_ENV!r}")
    return cast(PlaidEnvironment, value)


def _secret(environment: PlaidEnvironment) -> str:
    if environment == "sandbox":
        return settings.PLAID_SANDBOX_SECRET.strip()
    return settings.PLAID_PRODUCTION_SECRET.strip()


def _cipher() -> MultiFernet:
    keys = [key.strip() for key in settings.PLAID_TOKEN_ENCRYPTION_KEYS.split(",") if key.strip()]
    if not keys:
        raise PlaidConfigurationError("PLAID_TOKEN_ENCRYPTION_KEYS is not configured")
    try:
        return MultiFernet([Fernet(key) for key in keys])
    except ValueError as exc:
        raise PlaidConfigurationError("PLAID_TOKEN_ENCRYPTION_KEYS is not a valid key") from exc


def is_configured() -> bool:
    """Whether new links can be created: ID, secret, and cipher all present."""
    try:
        environment = link_environment()
        _cipher()
    except PlaidConfigurationError:
        return False
    return bool(settings.PLAID_CLIENT_ID.strip() and _secret(environment))


def plaid_client(environment: PlaidEnvironment) -> plaid_api.PlaidApi:
    """Client for one explicit environment; raises if it is not configured."""
    if environment not in _HOSTS:
        raise PlaidConfigurationError(f"Unsupported Plaid environment: {environment!r}")
    client_id = settings.PLAID_CLIENT_ID.strip()
    if not client_id:
        raise PlaidConfigurationError("PLAID_CLIENT_ID is not configured")
    secret = _secret(environment)
    if not secret:
        raise PlaidConfigurationError(f"PLAID_{environment.upper()}_SECRET is not configured")
    configuration = plaid.Configuration(
        host=_HOSTS[environment],
        api_key={"clientId": client_id, "secret": secret},
    )
    return plaid_api.PlaidApi(plaid.ApiClient(configuration))


def encrypt_access_token(access_token: str) -> str:
    return _cipher().encrypt(access_token.encode()).decode()


def decrypt_access_token(ciphertext: str) -> str:
    try:
        return _cipher().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        # Never include the ciphertext: it identifies the Item.
        raise PlaidConfigurationError("Stored Plaid access token cannot be decrypted") from exc
