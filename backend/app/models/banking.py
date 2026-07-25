"""Bank data models (provider: Stripe Financial Connections)."""

import datetime

from sqlalchemy import ForeignKey, Numeric, String, Text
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


class Account(Base):
    __tablename__ = "accounts"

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
    date: Mapped[datetime.date] = mapped_column(nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    category: Mapped[str | None] = mapped_column(String, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    synced_at: Mapped[datetime.datetime] = mapped_column(nullable=False)
