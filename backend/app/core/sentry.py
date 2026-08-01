"""Error reporting (optional, off unless a DSN is configured).

Logs answer "what happened"; this answers "what broke, where, and on which
request". They are complements, not substitutes — an unhandled exception in a
webhook handler is far easier to act on as a grouped issue with a stack trace
than as one line among thousands.

Everything here is shaped by the fact that this application handles people's
bank data, and an error reporter is a pipe to a third party:

* ``send_default_pii=False`` — no IP addresses, cookies, or user credentials.
* ``max_request_body_size="never"`` — request bodies never leave the process.
  A Stripe webhook body is a complete financial event; a link-session request
  carries account handles.
* the scrubber denylist is extended past Sentry's defaults, which know about
  ``Authorization`` and cookies but not about *our* secrets — the internal
  service token, the Stripe keys, the chat role's password.
* ``traces_sample_rate=0`` — errors only. Performance traces consume a separate
  quota on the free tier and would buy little on an app this size.

Unset DSN means this is a no-op, so development and CI report nothing.
"""

import logging

from app.core.config import settings

logger = logging.getLogger(__name__)

# Names whose values must never reach the error reporter. Matched by Sentry
# against header, cookie, and body keys, case-insensitively.
_EXTRA_SECRET_KEYS = [
    "x-internal-token",
    "internal_api_token",
    "stripe_secret_key",
    "stripe_webhook_secret",
    "clerk_secret_key",
    "chat_db_password",
    "anthropic_api_key",
    "langsmith_api_key",
    "access_token",
]


def configure_sentry() -> bool:
    """Initialise error reporting. Returns whether it was switched on.

    Import failures and bad configuration are swallowed deliberately: an
    observability tool that can stop the application from booting is a worse
    liability than no observability at all.
    """
    if not settings.SENTRY_DSN:
        return False

    try:
        import sentry_sdk
        from sentry_sdk.scrubber import DEFAULT_DENYLIST, EventScrubber

        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            environment=settings.SENTRY_ENVIRONMENT,
            send_default_pii=False,
            max_request_body_size="never",
            traces_sample_rate=0.0,
            event_scrubber=EventScrubber(denylist=DEFAULT_DENYLIST + _EXTRA_SECRET_KEYS),
        )
    except Exception:
        logger.exception("Sentry initialisation failed; continuing without error reporting")
        return False

    logger.info("Sentry error reporting enabled (environment=%s)", settings.SENTRY_ENVIRONMENT)
    return True
