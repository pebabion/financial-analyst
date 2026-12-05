"""Bank data models, independent of the aggregator that supplies them."""

import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Enrollment(Base):
    __tablename__ = "enrollments"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    institution_id: Mapped[str] = mapped_column(String, nullable=False)
    institution_name: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        nullable=False, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    disconnected_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class PlaidItem(Base):
    """One Plaid bank login behind one app connection (Enrollment).

    Holds the Item's long-lived credential, so it is backend-only: never
    granted to ``chat_readonly`` (see ``app.core.rls.EXPOSED_TABLES``) and
    never serialized into an API response. The access token is stored
    encrypted (``app.core.plaid``).
    """

    __tablename__ = "plaid_items"
    __table_args__ = (
        CheckConstraint(
            "environment IN ('sandbox', 'production')",
            name="ck_plaid_items_environment",
        ),
    )

    # Plaid's item_id.
    id: Mapped[str] = mapped_column(String, primary_key=True)
    enrollment_id: Mapped[str] = mapped_column(
        String, ForeignKey("enrollments.id"), nullable=False, unique=True
    )
    user_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    environment: Mapped[str] = mapped_column(String, nullable=False)
    access_token_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    institution_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # /transactions/sync position; written only together with the data it
    # covers, so a failed sync retries from the last complete page set.
    transactions_cursor: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Latest Item-level Plaid error code (e.g. ITEM_LOGIN_REQUIRED), or NULL.
    error_code: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        nullable=False, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    # Set once /item/remove succeeds. A disconnected enrollment whose Item is
    # not yet removed is still billed, so the worker retries until this is set.
    removed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class PlaidLinkSession(Base):
    """A Link token we issued, bound to the user and intent it was issued for.

    Stores a SHA-256 of the token rather than the token itself; the exchange
    request presents the token and we look it up by hash.
    """

    __tablename__ = "plaid_link_sessions"
    __table_args__ = (
        CheckConstraint("mode IN ('initial', 'update')", name="ck_plaid_link_sessions_mode"),
        CheckConstraint(
            "environment IN ('sandbox', 'production')",
            name="ck_plaid_link_sessions_environment",
        ),
    )

    link_token_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    enrollment_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("enrollments.id"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String, nullable=False)
    environment: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        nullable=False, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    expires_at: Mapped[datetime.datetime] = mapped_column(nullable=False)
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "superseded_by_account_id IS NULL OR superseded_by_account_id <> id",
            name="ck_accounts_not_self_superseded",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    enrollment_id: Mapped[str] = mapped_column(String, ForeignKey("enrollments.id"), nullable=False)
    institution_id: Mapped[str] = mapped_column(String, nullable=False)
    institution_name: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)
    subtype: Mapped[str] = mapped_column(String, nullable=False)
    currency: Mapped[str] = mapped_column(String, nullable=False)
    last_four: Mapped[str] = mapped_column(String(4), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    synced_at: Mapped[datetime.datetime] = mapped_column(nullable=False)
    # When we last *asked* the provider to refresh this account's balance — distinct
    # from balances.updated_at, which records when an answer came back.
    # Refreshes are billed per call and answered asynchronously by webhook, so
    # without this the account still looks stale while a refresh is in flight
    # and every page load bills another one. Worse, an account whose webhook
    # never arrives would look stale forever.
    balance_refresh_requested_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    # Same idea for the transaction feed, with one asymmetry: there is no
    # "answer arrived" clock to pair with it. A successful transactions refresh
    # that finds no new activity writes no rows, so max(transactions.synced_at)
    # would never advance and the account would look stale forever — re-asking
    # (and re-billing) every TTL. So for transactions the ask-clock alone is
    # what bounds cost, which is why it must be stamped before the call.
    transactions_refresh_requested_at: Mapped[datetime.datetime | None] = mapped_column(
        nullable=True
    )
    # Duplicate logical accounts remain as audit tombstones instead of being
    # deleted. Their live data is moved to the canonical account first.
    superseded_by_account_id: Mapped[str | None] = mapped_column(
        String,
        ForeignKey("accounts.id"),
        nullable=True,
        index=True,
    )
    superseded_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    supersession_reason: Mapped[str | None] = mapped_column(String, nullable=True)


class ProviderAccount(Base):
    """The provider's id for one stable logical account.

    ``Account.id`` belongs to our app and stays stable even if the provider
    issues a new account id on reconnect, so provider-facing operations and
    webhooks resolve through this table.
    """

    __tablename__ = "provider_accounts"
    __table_args__ = (
        Index(
            "uq_provider_accounts_current_account",
            "account_id",
            unique=True,
            postgresql_where=text("is_current"),
            sqlite_where=text("is_current = 1"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column(String, ForeignKey("accounts.id"), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    is_current: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"), default=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        nullable=False, default=lambda: datetime.datetime.now(datetime.UTC)
    )


class Balance(Base):
    __tablename__ = "balances"

    account_id: Mapped[str] = mapped_column(String, ForeignKey("accounts.id"), primary_key=True)
    available: Mapped[str | None] = mapped_column(Numeric(12, 2), nullable=True)
    ledger: Mapped[str | None] = mapped_column(Numeric(12, 2), nullable=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(nullable=False)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        String, ForeignKey("accounts.id"), nullable=False, index=True
    )
    provider_account_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("provider_accounts.id"),
        nullable=False,
        index=True,
    )
    date: Mapped[datetime.date] = mapped_column(nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    category: Mapped[str | None] = mapped_column(String, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    synced_at: Mapped[datetime.datetime] = mapped_column(nullable=False)
