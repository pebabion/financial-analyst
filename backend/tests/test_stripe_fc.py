"""Stripe Financial Connections: link session flow, persistence, entitlements."""

from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from stripe import APIConnectionError

import app.services.stripe_fc as stripe_service
from app.core.config import settings
from app.models.banking import (
    Account,
    Balance,
    Enrollment,
    FinancialConnectionSession,
    ProviderAccount,
    Transaction,
)
from app.models.user import User
from tests.conftest import TEST_USER_ID


def _fc_account(
    id="fca_1",
    name="Chase Checking",
    category="cash",
    subcategory="checking",
    last4="4242",
    institution="Chase",
):
    return SimpleNamespace(
        id=id,
        institution_name=institution,
        display_name=name,
        category=category,
        subcategory=subcategory,
        last4=last4,
        status="active",
        balance=SimpleNamespace(
            cash=SimpleNamespace(available={"usd": 123456}),
            current={"usd": 130000},
        ),
    )


@pytest.fixture
def stripe_mock(monkeypatch):
    """A fake StripeClient wired into the service; tests inspect its calls."""
    client = MagicMock()
    client.v1.customers.create.return_value = SimpleNamespace(id="cus_test1")
    client.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
        id="fcsess_new", client_secret="fcsess_new_secret_abc"
    )
    client.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
        id="fcsess_new",
        accounts=SimpleNamespace(data=[_fc_account()]),
    )
    monkeypatch.setattr(stripe_service, "stripe_client", lambda: client)
    monkeypatch.setattr(stripe_service, "stripe_relink_client", lambda: client)
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_x")
    return client


@pytest.fixture
def me(user_factory, auth_claims) -> User:
    # Linking a bank requires Pro; link tests run as a Pro user unless they
    # explicitly drop the claim.
    auth_claims["pla"] = "u:pro"
    return user_factory(TEST_USER_ID)


class TestLinkSession:
    def test_creates_stripe_customer_once_and_returns_client_secret(
        self, client, db, me, stripe_mock
    ):
        resp = client.post("/api/stripe/link-session")
        assert resp.status_code == 200
        assert resp.json() == {"id": "fcsess_new", "client_secret": "fcsess_new_secret_abc"}

        # Customer created and persisted on the user…
        stripe_mock.v1.customers.create.assert_called_once()
        db.refresh(me)
        assert me.stripe_customer_id == "cus_test1"

        # …and reused on the next session (no second create).
        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_second",
            client_secret="fcsess_second_secret_abc",
        )
        client.post("/api/stripe/link-session")
        stripe_mock.v1.customers.create.assert_called_once()
        holder = stripe_mock.v1.financial_connections.sessions.create.call_args.kwargs["params"][
            "account_holder"
        ]
        assert holder == {"type": "customer", "customer": "cus_test1"}

    def test_503_when_stripe_not_configured(self, client, me, monkeypatch):
        monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
        assert client.post("/api/stripe/link-session").status_code == 503

    def test_linking_requires_pro(self, client, me, stripe_mock, auth_claims):
        # Free user cannot link a bank.
        auth_claims.pop("pla", None)
        assert client.post("/api/stripe/link-session").status_code == 403
        # Pro user passes the gate.
        auth_claims["pla"] = "u:pro"
        assert client.post("/api/stripe/link-session").status_code == 200


class TestLinkEntitlement:
    """The paywall on bank linking, on both halves of the two-step flow."""

    @pytest.fixture
    def free_user(self, user_factory, auth_claims) -> User:
        auth_claims.pop("pla", None)
        return user_factory(TEST_USER_ID)

    @pytest.mark.parametrize(
        ("method", "path", "body"),
        [
            ("post", "/api/stripe/link-session", None),
            ("post", "/api/stripe/link-session/complete", {"session_id": "fcsess_new"}),
        ],
        ids=["create", "complete"],
    )
    def test_free_user_is_refused_with_a_machine_readable_code(
        self, client, free_user, stripe_mock, method, path, body
    ):
        resp = getattr(client, method)(path, json=body) if body else getattr(client, method)(path)

        assert resp.status_code == 403
        assert resp.json()["detail"]["code"] == "pro_required"

    def test_complete_is_gated_independently_of_create(
        self, client, free_user, stripe_mock, auth_claims
    ):
        """Losing Pro between the two calls must stop the link, not half-finish
        it — otherwise a lapsed user still lands a subscribed (billing) account."""
        auth_claims["pla"] = "u:pro"
        assert client.post("/api/stripe/link-session").status_code == 200

        auth_claims.pop("pla", None)
        resp = client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})

        assert resp.status_code == 403
        # Nothing was persisted, so no account got subscribed (and billed).
        assert client.get("/api/connections").json() == []


class TestCompleteLink:
    def test_marks_the_enrollment_subscribed(self, client, db, me, stripe_mock):
        """Linking subscribes in Stripe, so the flag the unsubscribe sweep
        reads must say so — otherwise we'd never turn the charge back off."""
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})

        assert db.query(Enrollment).one().transactions_subscribed is True

    def test_completed_session_cannot_be_replayed_to_change_state(
        self, client, db, me, stripe_mock
    ):
        """Completion is idempotent: replaying an old browser request cannot
        re-enable a transaction subscription changed by a later workflow."""
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        enrollment = db.query(Enrollment).one()
        enrollment.transactions_subscribed = False
        db.commit()

        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})

        db.refresh(enrollment)
        assert enrollment.transactions_subscribed is False

    def test_persists_enrollment_accounts_balance_and_subscribes(self, client, db, me, stripe_mock):
        resp = client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        assert resp.status_code == 201
        body = resp.json()
        assert body["institution_name"] == "Chase"

        enrollment = db.query(Enrollment).one()
        assert enrollment.user_id == TEST_USER_ID

        account = db.query(Account).one()
        assert account.enrollment_id == enrollment.id
        assert account.name == "Chase Checking"
        assert account.type == "cash"
        assert account.last_four == "4242"

        provider_link = db.get(ProviderAccount, "fca_1")
        assert provider_link.account_id == account.id
        assert provider_link.is_current is True

        balance = db.get(Balance, account.id)
        assert float(balance.available) == 1234.56  # cents → dollars
        assert float(balance.ledger) == 1300.00

        stripe_mock.v1.financial_connections.accounts.subscribe.assert_called_once_with(
            "fca_1", params={"features": ["transactions"]}
        )

    def test_completing_twice_is_idempotent(self, client, db, me, stripe_mock):
        for _ in range(2):
            resp = client.post(
                "/api/stripe/link-session/complete", json={"session_id": "fcsess_new"}
            )
            assert resp.status_code == 201
        assert db.query(Enrollment).count() == 1
        assert db.query(Account).count() == 1

    def test_same_accounts_from_a_new_session_reuse_the_active_enrollment(
        self, client, db, me, stripe_mock
    ):
        """Regression: reconnecting Chase returned new fca_ ids for the same
        real accounts, creating a duplicate connection and recurring charge."""
        first = client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        assert first.status_code == 201
        stripe_mock.v1.financial_connections.accounts.subscribe.reset_mock()

        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_duplicate",
            accounts=SimpleNamespace(data=[_fc_account(id="fca_duplicate")]),
        )
        duplicate = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_duplicate"},
        )

        assert duplicate.status_code == 201
        assert duplicate.json()["id"] == first.json()["id"]
        assert db.query(Enrollment).count() == 1
        assert db.query(Account).count() == 1
        stripe_mock.v1.financial_connections.accounts.subscribe.assert_not_called()

    def test_a_different_account_at_the_same_bank_is_not_collapsed(
        self, client, db, me, stripe_mock
    ):
        first = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_new"},
        )

        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_other",
            accounts=SimpleNamespace(
                data=[_fc_account(id="fca_other", name="Chase Savings", subcategory="savings")]
            ),
        )
        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_other"},
        )

        assert response.status_code == 201
        assert response.json()["id"] != first.json()["id"]
        assert db.query(Enrollment).count() == 2
        assert db.query(Account).count() == 2

    def test_relaxed_matching_requires_explicit_reconnect_intent(self, client, db, me, stripe_mock):
        first = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_new"},
        )
        changed = _fc_account(
            id="fca_similar",
            name="Chase Checking®",
            subcategory="savings",
        )
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_similar",
            accounts=SimpleNamespace(data=[changed]),
        )

        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_similar"},
        )

        assert response.status_code == 201
        assert response.json()["id"] != first.json()["id"]
        assert db.query(Enrollment).count() == 2

    def test_empty_session_is_a_400(self, client, me, stripe_mock):
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_empty", accounts=SimpleNamespace(data=[])
        )
        resp = client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_empty"})
        assert resp.status_code == 400

    def test_balance_parses_real_stripe_objects(self, client, db, me, stripe_mock):
        """Regression (prod 500): StripeObject currency maps have no .get() —
        the balance must parse attribute-style objects, and a parse failure
        must never fail the link itself."""
        from stripe import StripeObject

        fc = _fc_account()
        fc.balance = StripeObject.construct_from(
            {"cash": {"available": {"usd": 123456}}, "current": {"usd": 130000}}, "sk_test_x"
        )
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_new", accounts=SimpleNamespace(data=[fc])
        )
        resp = client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        assert resp.status_code == 201
        balance = db.query(Balance).one()
        assert float(balance.available) == 1234.56
        assert float(balance.ledger) == 1300.00

    def test_unparseable_balance_does_not_fail_the_link(self, client, db, me, stripe_mock):
        class ExplodingBalance:
            @property
            def cash(self):
                raise RuntimeError("shape from the future")

        fc = _fc_account()
        fc.balance = ExplodingBalance()  # parse raises; the link must survive
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_new", accounts=SimpleNamespace(data=[fc])
        )
        resp = client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        assert resp.status_code == 201  # enrollment + subscribe still land
        stripe_mock.v1.financial_connections.accounts.subscribe.assert_called_once()


class TestAccountResolution:
    def test_existing_provider_id_is_authoritative(self, client, db, me, stripe_mock):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        account = db.query(Account).one()
        changed_metadata = _fc_account(
            id="fca_1",
            name="A Completely Different Label",
            category="other",
            subcategory="other",
            last4="9999",
        )

        resolved = stripe_service._resolve_accounts(db, [account], [changed_metadata])

        assert resolved == {"fca_1": account}

    def test_duplicate_provider_id_is_rejected(self, db):
        incoming = _fc_account()
        with pytest.raises(ValueError, match="same account more than once"):
            stripe_service._resolve_accounts(db, [], [incoming, incoming])

    def test_relaxed_identity_requires_a_nonempty_last_four(self, client, db, me, stripe_mock):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        account = db.query(Account).one()
        account.last_four = ""
        incoming = _fc_account(last4="")

        assert stripe_service._stored_strong_key(account) is None
        assert stripe_service._provider_strong_key(incoming) is None

    def test_provider_id_from_another_connection_is_rejected(
        self,
        client,
        db,
        me,
        stripe_mock,
        enrollment_factory,
        account_factory,
    ):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        original = db.query(Account).one()
        other = account_factory(enrollment_factory())

        with pytest.raises(ValueError, match="another connection"):
            stripe_service._resolve_accounts(
                db,
                [original],
                [_fc_account(id=other.id)],
            )

    def test_two_provider_ids_cannot_resolve_to_one_account(self, client, db, me, stripe_mock):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        account = db.query(Account).one()
        db.add(
            ProviderAccount(
                id="fca_old",
                account_id=account.id,
                status="disconnected",
                is_current=False,
            )
        )
        db.commit()

        with pytest.raises(ValueError, match="same account"):
            stripe_service._resolve_accounts(
                db,
                [account],
                [_fc_account(id="fca_1"), _fc_account(id="fca_old")],
            )


class TestReconnect:
    def _disconnect_existing(self, client, db):
        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_new"},
        )
        enrollment = db.query(Enrollment).one()
        account = db.query(Account).one()
        old_link = db.get(ProviderAccount, "fca_1")
        enrollment.disconnected_at = datetime.now(UTC)
        account.status = "disconnected"
        old_link.status = "disconnected"
        db.commit()
        return response, enrollment, account, old_link

    def test_reconnect_replaces_provider_link_but_keeps_app_identity_and_history(
        self, client, db, me, stripe_mock
    ):
        _, enrollment, account, old_link = self._disconnect_existing(client, db)
        db.add(
            Transaction(
                id="fctxn_old_unique",
                account_id=account.id,
                provider_account_id=old_link.id,
                date=date(2026, 1, 1),
                description="HISTORICAL PAYMENT",
                amount=-42,
                status="posted",
                category=None,
                details=None,
                synced_at=datetime.now(UTC),
            )
        )
        db.commit()
        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_reconnect",
            client_secret="fcsess_reconnect_secret",
        )
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_reconnect",
            accounts=SimpleNamespace(data=[_fc_account(id="fca_replacement")]),
        )

        created = client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )
        assert created.status_code == 200
        completed = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_reconnect"},
        )

        assert completed.status_code == 201
        assert completed.json()["id"] == enrollment.id
        assert db.query(Enrollment).count() == 1
        assert db.query(Account).count() == 1
        db.refresh(enrollment)
        db.refresh(account)
        db.refresh(old_link)
        assert enrollment.disconnected_at is None
        assert account.status == "active"
        assert old_link.is_current is False
        replacement = db.get(ProviderAccount, "fca_replacement")
        assert replacement.account_id == account.id
        assert replacement.is_current is True
        assert db.get(Transaction, "fctxn_old_unique").account_id == account.id

    def test_metadata_drift_does_not_create_a_duplicate_card(self, client, db, me, stripe_mock):
        """Regression: Amex changed both the display label and subtype during
        reconnect, but category + unique last4 still identify the same card."""
        original_accounts = [
            _fc_account(
                id="fca_savings_old",
                name="High Yield Savings Acct",
                category="cash",
                subcategory="savings",
                last4="7050",
                institution="American Express",
            ),
            _fc_account(
                id="fca_card_old",
                name="Platinum Card",
                category="credit",
                subcategory="credit_card",
                last4="2004",
                institution="American Express",
            ),
        ]
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_new",
            accounts=SimpleNamespace(data=original_accounts),
        )
        assert (
            client.post(
                "/api/stripe/link-session/complete",
                json={"session_id": "fcsess_new"},
            ).status_code
            == 201
        )
        enrollment = db.query(Enrollment).one()
        original_card = db.query(Account).filter(Account.last_four == "2004").one()
        original_card_id = original_card.id
        enrollment.disconnected_at = datetime.now(UTC)
        for account in db.query(Account).all():
            account.status = "disconnected"
        for link in db.query(ProviderAccount).all():
            link.status = "disconnected"
        db.commit()

        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_amex_reconnect",
            client_secret="secret",
        )
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_amex_reconnect",
            accounts=SimpleNamespace(
                data=[
                    _fc_account(
                        id="fca_savings_new",
                        name="High Yield Savings Acct",
                        category="cash",
                        subcategory="savings",
                        last4="7050",
                        institution="American Express",
                    ),
                    _fc_account(
                        id="fca_card_new",
                        name="Platinum Card®",
                        category="credit",
                        subcategory="line_of_credit",
                        last4="2004",
                        institution="American Express",
                    ),
                ]
            ),
        )

        assert (
            client.post(
                "/api/stripe/link-session",
                json={"enrollment_id": enrollment.id},
            ).status_code
            == 200
        )
        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_amex_reconnect"},
        )

        assert response.status_code == 201
        assert db.query(Account).count() == 2
        card = db.query(Account).filter(Account.last_four == "2004").one()
        assert card.id == original_card_id
        assert card.name == "Platinum Card®"
        assert card.subtype == "line_of_credit"
        assert db.get(ProviderAccount, "fca_card_new").account_id == original_card_id

    def test_ambiguous_last_four_fails_instead_of_guessing(self, client, db, me, stripe_mock):
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_new",
            accounts=SimpleNamespace(
                data=[
                    _fc_account(
                        id="fca_card_a",
                        name="Card",
                        category="credit",
                        subcategory="credit_card",
                    ),
                    _fc_account(
                        id="fca_card_b",
                        name="Card",
                        category="credit",
                        subcategory="credit_card",
                    ),
                ]
            ),
        )
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        enrollment = db.query(Enrollment).one()
        enrollment.disconnected_at = datetime.now(UTC)
        for account in db.query(Account).all():
            account.status = "disconnected"
        for link in db.query(ProviderAccount).all():
            link.status = "disconnected"
        db.commit()

        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_ambiguous",
            client_secret="secret",
        )
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_ambiguous",
            accounts=SimpleNamespace(
                data=[
                    _fc_account(
                        id="fca_unknown",
                        name="Card",
                        category="credit",
                        subcategory="line_of_credit",
                    )
                ]
            ),
        )
        client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_ambiguous"},
        )

        assert response.status_code == 400
        assert "safely distinguish" in response.json()["detail"]
        assert db.get(ProviderAccount, "fca_unknown") is None

    def test_inactive_connection_uses_stripe_relink_authorization(
        self, client, db, me, stripe_mock, monkeypatch
    ):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        enrollment = db.query(Enrollment).one()
        account = db.query(Account).one()
        link = db.get(ProviderAccount, "fca_1")
        enrollment.provider_authorization_id = "fcauth_relink"
        account.status = "inactive"
        link.status = "inactive"
        db.commit()
        preview_client = MagicMock()
        preview_client.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_relink",
            client_secret="fcsess_relink_secret",
        )
        monkeypatch.setattr(stripe_service, "stripe_relink_client", lambda: preview_client)

        response = client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        assert response.status_code == 200
        params = preview_client.v1.financial_connections.sessions.create.call_args.kwargs["params"]
        assert params["relink_options"] == {"authorization": "fcauth_relink"}
        stripe_mock.v1.financial_connections.sessions.create.assert_not_called()

    def test_disconnected_connection_uses_and_validates_true_relink(
        self, client, db, me, stripe_mock, monkeypatch
    ):
        _, enrollment, account, link = self._disconnect_existing(client, db)
        enrollment.provider_authorization_id = "fcauth_old"
        db.commit()
        preview_client = MagicMock()
        preview_client.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_relink",
            client_secret="secret",
        )
        preview_client.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_relink",
            relink_result=SimpleNamespace(authorization="fcauth_new"),
            accounts=SimpleNamespace(data=[_fc_account(id="fca_relinked")]),
        )
        monkeypatch.setattr(stripe_service, "stripe_relink_client", lambda: preview_client)

        assert (
            client.post(
                "/api/stripe/link-session",
                json={"enrollment_id": enrollment.id},
            ).status_code
            == 200
        )
        params = preview_client.v1.financial_connections.sessions.create.call_args.kwargs["params"]
        assert params["relink_options"] == {"authorization": "fcauth_old"}
        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_relink"},
        )

        assert response.status_code == 201
        db.refresh(enrollment)
        db.refresh(account)
        db.refresh(link)
        assert enrollment.provider_authorization_id == "fcauth_new"
        assert enrollment.disconnected_at is None
        assert account.status == "active"
        assert link.is_current is False

    def test_relink_creation_provider_error_falls_back_to_reconnect(
        self, client, db, me, stripe_mock, monkeypatch
    ):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        enrollment = db.query(Enrollment).one()
        account = db.query(Account).one()
        link = db.get(ProviderAccount, "fca_1")
        enrollment.provider_authorization_id = "fcauth_old"
        account.status = "inactive"
        link.status = "inactive"
        db.commit()

        preview_client = MagicMock()
        preview_client.v1.financial_connections.sessions.create.side_effect = APIConnectionError(
            "preview unavailable"
        )
        monkeypatch.setattr(stripe_service, "stripe_relink_client", lambda: preview_client)
        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_fallback",
            client_secret="secret",
        )

        response = client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        assert response.status_code == 200
        assert response.json()["id"] == "fcsess_fallback"
        row = db.get(FinancialConnectionSession, "fcsess_fallback")
        assert row.mode == "reconnect"
        fallback_params = stripe_mock.v1.financial_connections.sessions.create.call_args.kwargs[
            "params"
        ]
        assert "relink_options" not in fallback_params

    def test_failed_relink_result_keeps_the_old_connection_unchanged(
        self, client, db, me, stripe_mock, monkeypatch
    ):
        _, enrollment, account, link = self._disconnect_existing(client, db)
        enrollment.provider_authorization_id = "fcauth_old"
        db.commit()
        preview_client = MagicMock()
        preview_client.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_failed_relink",
            client_secret="secret",
        )
        preview_client.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_failed_relink",
            relink_result=SimpleNamespace(
                authorization=None,
                failure_reason="no_account",
            ),
            accounts=SimpleNamespace(data=[_fc_account(id="fca_should_not_land")]),
        )
        monkeypatch.setattr(stripe_service, "stripe_relink_client", lambda: preview_client)
        client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_failed_relink"},
        )

        assert response.status_code == 400
        assert "could not relink" in response.json()["detail"]
        db.refresh(enrollment)
        db.refresh(account)
        db.refresh(link)
        assert enrollment.disconnected_at is not None
        assert account.status == "disconnected"
        assert link.is_current is True
        assert db.get(ProviderAccount, "fca_should_not_land") is None

    def test_inactive_connection_recovers_and_caches_authorization(
        self, client, db, me, stripe_mock, monkeypatch
    ):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        enrollment = db.query(Enrollment).one()
        account = db.query(Account).one()
        link = db.get(ProviderAccount, "fca_1")
        account.status = "inactive"
        link.status = "inactive"
        db.commit()
        preview_client = MagicMock()
        preview_client.v1.financial_connections.accounts.retrieve.return_value = SimpleNamespace(
            authorization="fcauth_recovered"
        )
        preview_client.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_relink",
            client_secret="fcsess_relink_secret",
        )
        monkeypatch.setattr(stripe_service, "stripe_relink_client", lambda: preview_client)

        response = client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        assert response.status_code == 200
        db.refresh(enrollment)
        assert enrollment.provider_authorization_id == "fcauth_recovered"
        params = preview_client.v1.financial_connections.sessions.create.call_args.kwargs["params"]
        assert params["relink_options"] == {"authorization": "fcauth_recovered"}

    def test_inactive_connection_falls_back_when_authorization_lookup_fails(
        self, client, db, me, stripe_mock, monkeypatch
    ):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        enrollment = db.query(Enrollment).one()
        account = db.query(Account).one()
        link = db.get(ProviderAccount, "fca_1")
        account.status = "inactive"
        link.status = "inactive"
        db.commit()
        preview_client = MagicMock()
        preview_client.v1.financial_connections.accounts.retrieve.side_effect = RuntimeError(
            "preview unavailable"
        )
        monkeypatch.setattr(stripe_service, "stripe_relink_client", lambda: preview_client)
        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_fallback",
            client_secret="fcsess_fallback_secret",
        )

        response = client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        assert response.status_code == 200
        stripe_mock.v1.financial_connections.sessions.create.assert_called_once()

    def test_active_connection_cannot_be_reconnected(self, client, db, me, stripe_mock):
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        enrollment = db.query(Enrollment).one()

        response = client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "This connection is already active"

    def test_reconnect_rejects_a_different_bank_without_superseding_old_link(
        self, client, db, me, stripe_mock
    ):
        _, enrollment, _, old_link = self._disconnect_existing(client, db)
        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_wrong",
            client_secret="fcsess_wrong_secret",
        )
        wrong = _fc_account(id="fca_wrong")
        wrong.institution_name = "Not Chase"
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_wrong",
            accounts=SimpleNamespace(data=[wrong]),
        )
        client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_wrong"},
        )

        assert response.status_code == 400
        db.refresh(old_link)
        assert old_link.is_current is True
        assert db.get(ProviderAccount, "fca_wrong") is None

    def test_reconnect_rejects_different_accounts_at_the_same_bank(
        self, client, db, me, stripe_mock
    ):
        _, enrollment, _, old_link = self._disconnect_existing(client, db)
        stripe_mock.v1.financial_connections.sessions.create.return_value = SimpleNamespace(
            id="fcsess_wrong_account",
            client_secret="fcsess_wrong_account_secret",
        )
        stripe_mock.v1.financial_connections.sessions.retrieve.return_value = SimpleNamespace(
            id="fcsess_wrong_account",
            accounts=SimpleNamespace(
                data=[
                    _fc_account(
                        id="fca_wrong_account",
                        name="Chase Savings",
                        subcategory="savings",
                    )
                ]
            ),
        )
        client.post(
            "/api/stripe/link-session",
            json={"enrollment_id": enrollment.id},
        )

        response = client.post(
            "/api/stripe/link-session/complete",
            json={"session_id": "fcsess_wrong_account"},
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "Reconnected accounts do not match this connection"
        db.refresh(old_link)
        assert old_link.is_current is True


class TestBankingApiServesStripeRows:
    def test_transactions_endpoint_serializes_stripe_shape(self, client, db, me, stripe_mock):
        """Regression (prod 500): the transactions endpoint must serialize
        Stripe-synced rows — which carry no Teller type — without blowing up."""
        client.post("/api/stripe/link-session/complete", json={"session_id": "fcsess_new"})
        account = db.query(Account).one()
        db.add(
            Transaction(
                id="fctxn_api1",
                account_id=account.id,
                provider_account_id="fca_1",
                date=datetime(2026, 7, 20, tzinfo=UTC).date(),
                description="ROCKET RIDES",
                amount=-12.50,
                status="posted",
                category=None,
                details=None,
                synced_at=datetime.now(UTC),
            )
        )
        db.commit()

        resp = client.get(f"/api/banking/accounts/{account.id}/transactions")
        assert resp.status_code == 200
        (txn,) = resp.json()
        assert txn["description"] == "ROCKET RIDES"
        assert "type" not in txn
