from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    # Demo/Live environment (product concept): sandbox | production.
    environment: Mapped[str] = mapped_column(String, nullable=False, server_default="sandbox")
    # Stripe Customer backing this user's Financial Connections sessions.
    stripe_customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
