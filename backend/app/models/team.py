import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Team(Base):
    """Represents a product team with routing, budget, and policy settings."""

    __tablename__ = "teams"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    rpm_limit: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    budget_inr: Mapped[float] = mapped_column(Float, default=5000.0, nullable=False)
    token_budget: Mapped[int] = mapped_column(Integer, default=1_000_000, nullable=False)
    blocked_topics: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    routing_policy: Mapped[str] = mapped_column(String(32), default="cheapest", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    api_keys = relationship("APIKey", back_populates="team", cascade="all, delete-orphan")
