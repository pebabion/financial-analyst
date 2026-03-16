import httpx

from app.core.config import settings


def get_teller_client(access_token: str) -> httpx.Client:
    """Return an httpx client configured with mTLS and Basic Auth for Teller API."""
    cert = None
    if settings.TELLER_CERT_PATH and settings.TELLER_KEY_PATH:
        cert = (settings.TELLER_CERT_PATH, settings.TELLER_KEY_PATH)

    return httpx.Client(
        base_url=settings.TELLER_BASE_URL,
        cert=cert,
        auth=(access_token, ""),
    )
