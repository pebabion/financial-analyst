"""Plaid client construction with request-scoped environment isolation."""

from typing import Literal

import plaid
from plaid.api import plaid_api

from app.core.config import settings

PlaidEnvironment = Literal["sandbox", "production"]


class PlaidConfigurationError(RuntimeError):
    """Raised when a Plaid client cannot be built safely."""


def get_plaid_client(environment: PlaidEnvironment) -> plaid_api.PlaidApi:
    """Build a Plaid client for the user's effective Demo/Live environment.

    Demo maps to Plaid Sandbox and Live maps to Plaid Production. The caller
    must pass the already-authorized effective environment; there is no global
    fallback that could accidentally route a Live request to Sandbox or vice
    versa.
    """

    client_id = settings.PLAID_CLIENT_ID.strip()
    if not client_id:
        raise PlaidConfigurationError("PLAID_CLIENT_ID is not configured")

    if environment == "sandbox":
        host = plaid.Environment.Sandbox
        secret = settings.PLAID_SANDBOX_SECRET.strip()
        secret_name = "PLAID_SANDBOX_SECRET"
    elif environment == "production":
        host = plaid.Environment.Production
        secret = settings.PLAID_PRODUCTION_SECRET.strip()
        secret_name = "PLAID_PRODUCTION_SECRET"
    else:
        raise PlaidConfigurationError(f"Unsupported Plaid environment: {environment}")

    if not secret:
        raise PlaidConfigurationError(f"{secret_name} is not configured")

    configuration = plaid.Configuration(
        host=host,
        api_key={"clientId": client_id, "secret": secret},
    )
    return plaid_api.PlaidApi(plaid.ApiClient(configuration))
