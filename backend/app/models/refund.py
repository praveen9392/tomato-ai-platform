import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MockOrder(Base):
    """Mock order record for the refund-resolution reference agent."""

    __tablename__ = "mock_orders"

    order_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id"), primary_key=True, index=True
    )
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    item_name: Mapped[str] = mapped_column(String(128), nullable=False)
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    days_since_delivery: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_perishable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class RefundRequest(Base):
    """Refund request created by the refund-resolution reference agent."""

    __tablename__ = "refund_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["order_id", "team_id"],
            ["mock_orders.order_id", "mock_orders.team_id"],
        ),
        UniqueConstraint("order_id", "team_id", name="uq_refund_request_order_team"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # approved, rejected
    refund_amount_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    resolution_note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
