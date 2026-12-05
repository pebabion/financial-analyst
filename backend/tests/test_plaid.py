"""Plaid foundation: config, token encryption, Link, exchange, removal."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import plaid
import pytest
from cryptography.fernet import Fernet
from plaid import ApiException
from sqlalchemy import select

import app.services.plaid_link as plaid_link
from app.core import plaid as plaid_core
from app.core.config import settings
from app.core.plaid import (
    PlaidConfigurationError,
    decrypt_access_token,
    encrypt_access_token,
    is_configured,
    plaid_client,
)
from app.models.banking import (
    Account,
    Balance,
    Enrollment,
    PlaidItem,
    PlaidLinkSession,
    ProviderAccount,
)
from app.services.plaid_accounts import app_account_type, app_subtype, upsert_item_accounts
from tests.conftest import TEST_USER_ID

KEY = Fernet.generate_key().decode()
LINK_TOKEN = "link-sandbox-abc"
ACCESS_TOKEN = "access-sandbox-secret"


@pytest.fixture
def plaid_settings(monkeypatch):
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "client_123")
    monkeypatch.setattr(settings, "PLAID_ENV", "sandbox")
    monkeypatch.setattr(settings, "PLAID_SANDBOX_SECRET", "sandbox_secret")
    monkeypatch.setattr(settings, "PLAID_PRODUCTION_SECRET", "")
    monkeypatch.setattr(settings, "PLAID_TOKEN_ENCRYPTION_KEYS", KEY)
    monkeypatch.setattr(settings, "PLAID_WEBHOOK_URL", "")
    monkeypatch.setattr(settings, "PLAID_REDIRECT_URI", "")


def _api_error(code: str, status: int = 400) -> ApiException:
    exc = ApiException(status=status, reason="Bad Request")
    exc.body = json.dumps({"error_code": code, "error_message": "nope"})
    return exc


def _plaid_account(
    account_id="acct_checking",
    name="Plaid Checking",
    type_="depository",
    subtype="checking",
    mask="0000",
    available=100.1,
    current=110.2,
    last_updated=None,
):
    return SimpleNamespace(
        account_id=account_id,
        name=name,
        official_name=None,
        type=type_,
        subtype=subtype,
        mask=mask,
        balances=SimpleNamespace(
            available=available,
            current=current,
            iso_currency_code="USD",
            last_updated_datetime=last_updated,
        ),
    )


@pytest.fixture
def plaid_mock(monkeypatch, plaid_settings):
    client = MagicMock()
    client.link_token_create.return_value = SimpleNamespace(
        link_token=LINK_TOKEN, expiration=datetime.now(UTC) + timedelta(hours=4)
    )
    client.item_public_token_exchange.return_value = SimpleNamespace(
        access_token=ACCESS_TOKEN, item_id="item_1"
    )
    client.accounts_get.return_value = SimpleNamespace(
        item=SimpleNamespace(institution_id="ins_109508", institution_name="First Platypus Bank"),
        accounts=[
            _plaid_account(),
            _plaid_account(
                account_id="acct_card",
                name="Plaid Credit Card",
                type_="credit",
                subtype="credit card",
                mask="3333",
                available=4590.0,
                current=410.0,
            ),
        ],
    )
    environments: list[str] = []

    def _factory(environment):
        environments.append(environment)
        return client

    monkeypatch.setattr(plaid_link, "plaid_client", _factory)
    client.environments = environments
    return client


@pytest.fixture
def pro(auth_claims, user_factory):
    auth_claims["pla"] = "u:pro"
    return user_factory()


# ─── Config and encryption ─────────────────────────────────────────


class TestConfig:
    def test_configured_needs_id_secret_and_key(self, plaid_settings, monkeypatch):
        assert is_configured()
        for name in ("PLAID_CLIENT_ID", "PLAID_SANDBOX_SECRET", "PLAID_TOKEN_ENCRYPTION_KEYS"):
            monkeypatch.setattr(settings, name, "")
            assert not is_configured(), name
            monkeypatch.undo()
            plaid_settings_restore(monkeypatch)

    def test_production_needs_its_own_secret(self, plaid_settings, monkeypatch):
        # No silent fallback to the Sandbox secret.
        monkeypatch.setattr(settings, "PLAID_ENV", "production")
        assert not is_configured()
        with pytest.raises(PlaidConfigurationError, match="PRODUCTION_SECRET"):
            plaid_client("production")

    def test_unknown_environment_is_rejected(self, plaid_settings, monkeypatch):
        monkeypatch.setattr(settings, "PLAID_ENV", "development")
        assert not is_configured()
        with pytest.raises(PlaidConfigurationError):
            plaid_client("development")  # type: ignore[arg-type]

    def test_bad_key_is_not_configured(self, plaid_settings, monkeypatch):
        monkeypatch.setattr(settings, "PLAID_TOKEN_ENCRYPTION_KEYS", "not-a-fernet-key")
        assert not is_configured()

    def test_client_uses_the_environment_host_and_secret(self, plaid_settings, monkeypatch):
        monkeypatch.setattr(settings, "PLAID_PRODUCTION_SECRET", "prod_secret")
        sandbox = plaid_client("sandbox").api_client.configuration
        production = plaid_client("production").api_client.configuration
        assert sandbox.host == plaid.Environment.Sandbox
        assert sandbox.api_key["secret"] == "sandbox_secret"
        assert production.host == plaid.Environment.Production
        assert production.api_key["secret"] == "prod_secret"


def plaid_settings_restore(monkeypatch):
    monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "client_123")
    monkeypatch.setattr(settings, "PLAID_ENV", "sandbox")
    monkeypatch.setattr(settings, "PLAID_SANDBOX_SECRET", "sandbox_secret")
    monkeypatch.setattr(settings, "PLAID_TOKEN_ENCRYPTION_KEYS", KEY)


class TestEncryption:
    def test_round_trip_without_storing_plaintext(self, plaid_settings):
        ciphertext = encrypt_access_token(ACCESS_TOKEN)
        assert ACCESS_TOKEN not in ciphertext
        assert decrypt_access_token(ciphertext) == ACCESS_TOKEN

    def test_rotation_keeps_old_tokens_readable(self, plaid_settings, monkeypatch):
        old = encrypt_access_token(ACCESS_TOKEN)
        monkeypatch.setattr(
            settings, "PLAID_TOKEN_ENCRYPTION_KEYS", f"{Fernet.generate_key().decode()},{KEY}"
        )
        assert decrypt_access_token(old) == ACCESS_TOKEN

    def test_wrong_key_fails_without_leaking(self, plaid_settings, monkeypatch):
        ciphertext = encrypt_access_token(ACCESS_TOKEN)
        monkeypatch.setattr(settings, "PLAID_TOKEN_ENCRYPTION_KEYS", Fernet.generate_key().decode())
        with pytest.raises(PlaidConfigurationError) as info:
            decrypt_access_token(ciphertext)
        assert ciphertext not in str(info.value)

    def test_missing_key_refuses_to_encrypt(self, plaid_settings, monkeypatch):
        monkeypatch.setattr(settings, "PLAID_TOKEN_ENCRYPTION_KEYS", " , ")
        with pytest.raises(PlaidConfigurationError):
            plaid_core.encrypt_access_token(ACCESS_TOKEN)


# ─── Mapping to the app's conventions ──────────────────────────────


class TestAccountMapping:
    @pytest.mark.parametrize(
        ("plaid_type", "expected"),
        [
            ("depository", "cash"),
            ("credit", "credit"),
            ("loan", "credit"),
            ("investment", "investment"),
            ("brokerage", "investment"),
            ("other", "other"),
            (None, "other"),
        ],
    )
    def test_types(self, plaid_type, expected):
        assert app_account_type(plaid_type) == expected

    def test_subtype_matches_stripe_shape(self):
        assert app_subtype("credit card") == "credit_card"
        assert app_subtype(None) == "other"

    def test_balances(self, db, enrollment_factory):
        enrollment = enrollment_factory()
        stamped = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
        cash, card, mortgage = upsert_item_accounts(
            db,
            enrollment,
            [
                _plaid_account(available=100.1, current=110.2, last_updated=stamped),
                _plaid_account(
                    account_id="c", type_="credit", subtype="credit card", available=900.0
                ),
                _plaid_account(account_id="m", type_="loan", subtype="mortgage", current=250000),
            ],
        )
        db.commit()
        cash_balance = db.get(Balance, cash.id)
        # Currency units, exact decimals: no division by 100, no float drift.
        assert cash_balance.available == Decimal("100.10")
        assert cash_balance.ledger == Decimal("110.20")
        assert cash_balance.updated_at.replace(tzinfo=None) == stamped.replace(tzinfo=None)
        card_balance = db.get(Balance, card.id)
        # What is owed is negative; remaining credit is not the holder's money.
        assert card_balance.ledger == Decimal("-110.20")
        assert card_balance.available is None
        assert db.get(Balance, mortgage.id).ledger == Decimal("-250000.00")
        assert card.type == "credit" and card.subtype == "credit_card"

    def test_resync_keeps_app_ids(self, db, enrollment_factory):
        enrollment = enrollment_factory()
        (first,) = upsert_item_accounts(db, enrollment, [_plaid_account()])
        db.commit()
        (again,) = upsert_item_accounts(db, enrollment, [_plaid_account(name="Renamed")])
        db.commit()
        assert again.id == first.id
        assert again.name == "Renamed"

    def test_account_owned_by_another_connection_is_rejected(self, db, enrollment_factory):
        one, two = enrollment_factory(), enrollment_factory()
        upsert_item_accounts(db, one, [_plaid_account()])
        db.commit()
        with pytest.raises(ValueError, match="another connection"):
            upsert_item_accounts(db, two, [_plaid_account()])


# ─── Link token ────────────────────────────────────────────────────


class TestLinkToken:
    def test_unconfigured_is_503(self, client, pro, monkeypatch):
        monkeypatch.setattr(settings, "PLAID_CLIENT_ID", "")
        assert client.post("/api/plaid/link-token").status_code == 503

    def test_free_user_is_403(self, client, user_factory, plaid_mock):
        user_factory()
        response = client.post("/api/plaid/link-token")
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "pro_required"
        plaid_mock.link_token_create.assert_not_called()

    def test_issues_token_and_stores_only_its_hash(self, client, db, pro, plaid_mock):
        response = client.post("/api/plaid/link-token")
        assert response.status_code == 200
        assert response.json()["link_token"] == LINK_TOKEN

        session = db.execute(select(PlaidLinkSession)).scalar_one()
        assert session.link_token_sha256 == hashlib.sha256(LINK_TOKEN.encode()).hexdigest()
        assert session.user_id == TEST_USER_ID
        assert session.mode == "initial"
        assert session.environment == "sandbox"

        request = plaid_mock.link_token_create.call_args.args[0]
        assert request.user.client_user_id == TEST_USER_ID
        assert [str(p) for p in request.products] == ["transactions"]
        assert request.transactions.days_requested == 730
        assert "webhook" not in request
        assert "redirect_uri" not in request

    def test_passes_webhook_and_redirect_when_set(self, client, pro, plaid_mock, monkeypatch):
        monkeypatch.setattr(settings, "PLAID_WEBHOOK_URL", "https://x.test/api/plaid/webhook")
        monkeypatch.setattr(settings, "PLAID_REDIRECT_URI", "https://x.test/plaid/oauth")
        client.post("/api/plaid/link-token")
        request = plaid_mock.link_token_create.call_args.args[0]
        assert request.webhook == "https://x.test/api/plaid/webhook"
        assert request.redirect_uri == "https://x.test/plaid/oauth"


# ─── Exchange ──────────────────────────────────────────────────────


def _exchange(client, link_token=LINK_TOKEN, public_token="public-sandbox-1"):
    return client.post(
        "/api/plaid/exchange", json={"link_token": link_token, "public_token": public_token}
    )


class TestExchange:
    def test_creates_connection_item_accounts_and_balances(self, client, db, pro, plaid_mock):
        client.post("/api/plaid/link-token")
        response = _exchange(client)
        assert response.status_code == 201
        body = response.json()
        assert body["institution_name"] == "First Platypus Bank"
        assert body["state"] == "active"
        assert "access_token" not in json.dumps(body)

        enrollment = db.get(Enrollment, body["id"])
        assert enrollment.institution_id == "ins_109508"
        item = db.get(PlaidItem, "item_1")
        assert item.enrollment_id == enrollment.id
        assert item.environment == "sandbox"
        assert ACCESS_TOKEN not in item.access_token_ciphertext
        assert decrypt_access_token(item.access_token_ciphertext) == ACCESS_TOKEN

        accounts = db.execute(select(Account).where(Account.enrollment_id == enrollment.id)).all()
        assert len(accounts) == 2
        assert db.get(ProviderAccount, "acct_card") is not None
        session = db.execute(select(PlaidLinkSession)).scalar_one()
        assert session.completed_at is not None and session.enrollment_id == enrollment.id

    def test_retry_returns_the_same_connection(self, client, db, pro, plaid_mock):
        client.post("/api/plaid/link-token")
        first = _exchange(client).json()
        second = _exchange(client)
        assert second.status_code == 201
        assert second.json()["id"] == first["id"]
        assert plaid_mock.item_public_token_exchange.call_count == 1

    def test_unknown_link_token(self, client, pro, plaid_mock):
        assert _exchange(client, link_token="link-forged").status_code == 400
        plaid_mock.item_public_token_exchange.assert_not_called()

    def test_another_users_link_token(self, client, db, pro, plaid_mock):
        db.add(
            PlaidLinkSession(
                link_token_sha256=hashlib.sha256(LINK_TOKEN.encode()).hexdigest(),
                user_id="user_someone_else",
                mode="initial",
                environment="sandbox",
                expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1),
            )
        )
        db.commit()
        assert _exchange(client).status_code == 400
        plaid_mock.item_public_token_exchange.assert_not_called()

    def test_expired_link_token(self, client, db, pro, plaid_mock):
        client.post("/api/plaid/link-token")
        session = db.execute(select(PlaidLinkSession)).scalar_one()
        session.expires_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1)
        db.commit()
        response = _exchange(client)
        assert response.status_code == 400
        assert "expired" in response.json()["detail"]

    def test_update_mode_session_cannot_add_a_connection(self, client, db, pro, plaid_mock):
        client.post("/api/plaid/link-token")
        db.execute(select(PlaidLinkSession)).scalar_one().mode = "update"
        db.commit()
        assert _exchange(client).status_code == 400

    def test_free_user_is_403(self, client, user_factory, plaid_mock):
        user_factory()
        assert _exchange(client).status_code == 403

    def test_plaid_rejecting_the_public_token(self, client, db, pro, plaid_mock):
        client.post("/api/plaid/link-token")
        plaid_mock.item_public_token_exchange.side_effect = _api_error("INVALID_PUBLIC_TOKEN")
        assert _exchange(client).status_code == 400
        assert db.execute(select(PlaidItem)).first() is None

    def test_accounts_failure_still_keeps_the_billed_item(self, client, db, pro, plaid_mock):
        client.post("/api/plaid/link-token")
        plaid_mock.accounts_get.side_effect = _api_error("INTERNAL_SERVER_ERROR", 500)
        response = _exchange(client)
        assert response.status_code == 201
        assert db.get(PlaidItem, "item_1") is not None
        assert db.execute(select(Account)).first() is None

    def test_persist_failure_removes_the_item_at_plaid(
        self, client, db, pro, plaid_mock, monkeypatch
    ):
        client.post("/api/plaid/link-token")

        def _boom(*args, **kwargs):
            raise RuntimeError("database went away")

        monkeypatch.setattr(plaid_link, "upsert_item_accounts", _boom)
        with pytest.raises(RuntimeError):
            _exchange(client)
        request = plaid_mock.item_remove.call_args.args[0]
        assert request.access_token == ACCESS_TOKEN
        assert db.execute(select(PlaidItem)).first() is None


# ─── Disconnect and removal ────────────────────────────────────────


@pytest.fixture
def linked(client, db, pro, plaid_mock):
    client.post("/api/plaid/link-token")
    return db.get(Enrollment, _exchange(client).json()["id"])


class TestRemoval:
    def test_disconnect_removes_the_item(self, client, db, linked, plaid_mock):
        assert client.delete(f"/api/connections/{linked.id}").status_code == 204
        db.expire_all()
        assert db.get(Enrollment, linked.id).disconnected_at is not None
        assert db.get(PlaidItem, "item_1").removed_at is not None
        assert plaid_mock.item_remove.call_args.args[0].access_token == ACCESS_TOKEN
        assert {a.status for a in db.execute(select(Account)).scalars()} == {"disconnected"}

    def test_failed_removal_is_retried(self, client, db, linked, plaid_mock):
        plaid_mock.item_remove.side_effect = _api_error("INTERNAL_SERVER_ERROR", 500)
        assert client.delete(f"/api/connections/{linked.id}").status_code == 204
        db.expire_all()
        assert db.get(Enrollment, linked.id).disconnected_at is not None
        assert db.get(PlaidItem, "item_1").removed_at is None

        plaid_mock.item_remove.side_effect = None
        assert plaid_link.remove_pending_items(db) == 1
        db.expire_all()
        assert db.get(PlaidItem, "item_1").removed_at is not None
        assert plaid_link.remove_pending_items(db) == 0

    def test_already_removed_counts_as_removed(self, client, db, linked, plaid_mock):
        plaid_mock.item_remove.side_effect = _api_error("ITEM_NOT_FOUND")
        client.delete(f"/api/connections/{linked.id}")
        db.expire_all()
        assert db.get(PlaidItem, "item_1").removed_at is not None

    def test_removal_uses_the_items_own_environment(self, client, db, linked, plaid_mock):
        item = db.get(PlaidItem, "item_1")
        item.environment = "production"
        db.commit()
        plaid_mock.environments.clear()
        client.delete(f"/api/connections/{linked.id}")
        assert plaid_mock.environments == ["production"]

    def test_live_items_are_left_alone(self, db, linked, plaid_mock):
        assert plaid_link.remove_pending_items(db) == 0
        plaid_mock.item_remove.assert_not_called()
