"""Bank data models (provider: Stripe Financial Connections)."""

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
    # Whether this connection's accounts are subscribed to Stripe transaction
    # refreshes — a recurring per-institution monthly charge, so it is turned
    # off when a user stops paying and back on when they return. Distinct from
    # `disconnected_at`: unsubscribing is reversible and keeps all synced data,
    # disconnecting is the user throwing the connection away.
    transactions_subscribed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"), default=True
    )
    # Stable Stripe authorization behind the current provider links. This is
    # available on the Financial Connections preview API and lets an inactive
    # connection relink in place instead of collecting replacement accounts.
    provider_authorization_id: Mapped[str | None] = mapped_column(String, nullable=True)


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
    # When we last *asked* Stripe to refresh this account's balance — distinct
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
    """Replaceable Stripe identity for one stable logical account.

    ``Account.id`` belongs to our app and remains stable across reconnects.
    Stripe may mint a new ``fca_`` id each time the user authenticates, so
    provider-facing operations and webhooks resolve through this table.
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


class FinancialConnectionSession(Base):
    """Audit record tying a Stripe session to an app connection and intent."""

    __tablename__ = "financial_connection_sessions"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('initial', 'reconnect', 'relink')",
            name="ck_financial_connection_sessions_mode",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    enrollment_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("enrollments.id"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        nullable=False, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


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
