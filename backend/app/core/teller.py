import httpx

from app.core.config import settings


def get_teller_client() -> httpx.Client:
    """Return an httpx client configured with mTLS and Basic Auth for Teller API."""
    return httpx.Client(
        base_url=settings.TELLER_BASE_URL,
        cert=(settings.TELLER_CERT_PATH, settings.TELLER_KEY_PATH),
        auth=(settings.TELLER_ACCESS_TOKEN, ""),
    )
