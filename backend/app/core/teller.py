import os

import httpx

from app.core.config import settings


class TellerCertificateError(RuntimeError):
    """Raised when a live enrollment needs mTLS certs that aren't configured."""


def get_teller_client(access_token: str, environment: str = "sandbox") -> httpx.Client:
    """Return an httpx client for the Teller API.

    Teller's sandbox needs no client certificate; live environments
    (development/production) require mutual TLS. We present the configured
    certs for any non-sandbox environment and fail loudly if they're missing,
    rather than letting httpx raise an opaque file error mid-request.
    """
    cert = None
    if environment != "sandbox":
        cert_path = settings.TELLER_CERT_PATH
        key_path = settings.TELLER_KEY_PATH
        if not (cert_path and key_path and os.path.exists(cert_path) and os.path.exists(key_path)):
            raise TellerCertificateError(
                f"Live environment '{environment}' requires Teller mTLS certificates, but "
                "TELLER_CERT_PATH / TELLER_KEY_PATH are not configured or do not exist."
            )
        cert = (cert_path, key_path)

    return httpx.Client(
        base_url=settings.TELLER_BASE_URL,
        cert=cert,
        auth=(access_token, ""),
    )
