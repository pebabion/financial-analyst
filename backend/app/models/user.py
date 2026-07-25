import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    # Stripe Customer backing this user's Financial Connections sessions.
    stripe_customer_id: Mapped[str | None] = mapped_column(String, nullable=True)

    # ── Plan and activity, mirrored off the verified Clerk claims ──────
    # Written by app.core.auth.ensure_user_synced on the request path. The
    # request path reads the plan straight from the JWT; these columns exist
    # for the code that runs *without* a JWT — the daily refresh sweep and
    # downgrade reconciliation, which need to know a user's plan and whether
    # they are still around. Deliberately nullable: every row predating this
    # column has NULL, and NULL must read as "not Pro" / "dormant", never as
    # a fresh Pro user.
    plan: Mapped[str | None] = mapped_column(String, nullable=True)
    plan_synced_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    last_active_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
