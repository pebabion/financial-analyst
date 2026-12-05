"""Live round trip against Plaid Sandbox. Skipped unless Sandbox keys are set.

Run locally once PLAID_CLIENT_ID and PLAID_SANDBOX_SECRET are in .env:

    cd backend && .venv/bin/pytest tests/test_plaid_sandbox.py --no-cov

Always forced to Sandbox, so it can never spend a Production Item. It skips
Link's UI by minting the public token with /sandbox/public_token/create.
"""

import pytest
from cryptography.fernet import Fernet
from plaid.model.products import Products
from plaid.model.sandbox_public_token_create_request import SandboxPublicTokenCreateRequest
from sqlalchemy import select

from app.core.config import settings
from app.core.plaid import plaid_client
from app.models.banking import Account, Balance, PlaidItem
from app.services.plaid_link import create_link_token, exchange_public_token, remove_item

pytestmark = pytest.mark.skipif(
    not (settings.PLAID_CLIENT_ID and settings.PLAID_SANDBOX_SECRET),
    reason="Plaid Sandbox keys are not configured",
)

# Plaid's Sandbox test bank ("First Platypus Bank").
SANDBOX_INSTITUTION = "ins_109508"


def test_link_exchange_and_remove(db, user_factory, monkeypatch):
    monkeypatch.setattr(settings, "PLAID_ENV", "sandbox")
    if not settings.PLAID_TOKEN_ENCRYPTION_KEYS:
        monkeypatch.setattr(settings, "PLAID_TOKEN_ENCRYPTION_KEYS", Fernet.generate_key().decode())
    user = user_factory()

    link = create_link_token(db, user)
    public = plaid_client("sandbox").sandbox_public_token_create(
        SandboxPublicTokenCreateRequest(
            institution_id=SANDBOX_INSTITUTION, initial_products=[Products("transactions")]
        )
    )
    enrollment = exchange_public_token(db, user.id, link["link_token"], public.public_token)

    item = db.execute(select(PlaidItem)).scalar_one()
    try:
        assert enrollment.institution_name
        accounts = db.execute(select(Account)).scalars().all()
        assert accounts, "Sandbox Item returned no accounts"
        assert {a.type for a in accounts} <= {"cash", "credit", "investment", "other"}
        assert db.execute(select(Balance)).first() is not None
    finally:
        assert remove_item(db, item)
        db.commit()
