"""Verify and act on Plaid webhooks.

The webhook route is public, so nothing in a body is trusted until its
``Plaid-Verification`` header checks out (https://plaid.com/docs/api/webhooks/webhook-verification/):

1. The header is a JWT signed with ES256 by a key Plaid publishes; we fetch
   that key by its ``kid`` from Plaid itself and cache it.
2. The JWT's ``iat`` must be under five minutes old, so a captured webhook
   can't be replayed later.
3. Its ``request_body_sha256`` must match the body we received, so a real
   signature can't be attached to a forged body.

The body's ``environment`` field picks which Plaid environment to fetch the
key from. That field is unverified, but it only chooses where to ask; the
signature still has to verify against a key Plaid serves.

Webhooks only *signal*. A verified webhook never carries data we store; it
tells us to fetch (sync) or records that the user must sign in again.
"""

import hashlib
import hmac
import json
import logging
import time
from typing import Any

import jwt
from plaid import ApiException
from plaid.model.webhook_verification_key_get_request import WebhookVerificationKeyGetRequest
from sqlalchemy.orm import Session

from app.core.plaid import plaid_client
from app.models.banking import PlaidItem
from app.services.plaid_sync import NEEDS_USER_CODES, mark_item_healthy, mark_item_needs_user

logger = logging.getLogger(__name__)

MAX_AGE_SECONDS = 5 * 60
_ENVIRONMENTS = {"sandbox", "production"}
# (environment, kid) -> JWK dict. Plaid rotates keys rarely; a process
# restart clears this.
_key_cache: dict[tuple[str, str], dict[str, Any]] = {}


class WebhookVerificationError(Exception):
    """The webhook can't be shown to come from Plaid."""


def _verification_key(environment: str, kid: str) -> dict[str, Any]:
    cached = _key_cache.get((environment, kid))
    if cached is not None:
        return cached
    try:
        response = plaid_client(environment).webhook_verification_key_get(
            WebhookVerificationKeyGetRequest(key_id=kid)
        )
    except ApiException as exc:
        raise WebhookVerificationError("unknown signing key") from exc
    key = response.key.to_dict()
    if key.get("expired_at") is not None:
        raise WebhookVerificationError("expired signing key")
    _key_cache[(environment, kid)] = key
    return key


def verify_webhook(body: bytes, verification_header: str | None) -> dict[str, Any]:
    """Return the parsed body if Plaid signed it, else raise."""
    if not verification_header:
        raise WebhookVerificationError("missing Plaid-Verification header")
    try:
        header = jwt.get_unverified_header(verification_header)
    except jwt.PyJWTError as exc:
        raise WebhookVerificationError("malformed JWT") from exc
    if header.get("alg") != "ES256" or not header.get("kid"):
        raise WebhookVerificationError("unexpected JWT algorithm or key id")

    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise WebhookVerificationError("body is not JSON") from exc
    environment = str(payload.get("environment", "")).lower() if isinstance(payload, dict) else ""
    if environment not in _ENVIRONMENTS:
        raise WebhookVerificationError("unknown environment")

    jwk = _verification_key(environment, header["kid"])
    try:
        public_key = jwt.PyJWK(
            {"kty": jwk.get("kty"), "crv": jwk.get("crv"), "x": jwk.get("x"), "y": jwk.get("y")},
            algorithm="ES256",
        ).key
        claims = jwt.decode(
            verification_header,
            key=public_key,
            algorithms=["ES256"],
            options={"require": ["iat"], "verify_aud": False},
        )
    except jwt.PyJWTError as exc:
        raise WebhookVerificationError("bad signature") from exc

    if time.time() - float(claims["iat"]) > MAX_AGE_SECONDS:
        raise WebhookVerificationError("webhook too old")
    expected = str(claims.get("request_body_sha256", ""))
    if not hmac.compare_digest(expected, hashlib.sha256(body).hexdigest()):
        raise WebhookVerificationError("body does not match signature")
    return payload


def handle_webhook(db: Session, payload: dict[str, Any]) -> str | None:
    """Apply a verified webhook. Returns an Item id to sync, if any. Commits."""
    webhook_type = payload.get("webhook_type")
    code = payload.get("webhook_code")
    item_id = payload.get("item_id")
    item = db.get(PlaidItem, item_id) if item_id else None
    if item is None or item.removed_at is not None:
        logger.info("Plaid webhook %s/%s for an unknown or removed item", webhook_type, code)
        return None

    if webhook_type == "TRANSACTIONS" and code == "SYNC_UPDATES_AVAILABLE":
        return item.id

    if webhook_type == "ITEM":
        if code == "ERROR":
            error = payload.get("error") or {}
            error_code = error.get("error_code") if isinstance(error, dict) else None
            if error_code in NEEDS_USER_CODES:
                mark_item_needs_user(db, item, error_code)
                db.commit()
            else:
                logger.warning("Plaid item error for %s: %s", item.id, error_code)
            return None
        if code in {
            "PENDING_EXPIRATION",
            "PENDING_DISCONNECT",
            "USER_PERMISSION_REVOKED",
            "USER_ACCOUNT_REVOKED",
        }:
            mark_item_needs_user(db, item, code)
            db.commit()
            return None
        if code == "LOGIN_REPAIRED":
            mark_item_healthy(db, item)
            db.commit()
            return item.id

    logger.info("Plaid webhook %s/%s ignored", webhook_type, code)
    return None
