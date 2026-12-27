"""mock_orders_composite_pk

Revision ID: 8d0ed184a0cf
Revises: f170e24fd09b
Create Date: 2026-12-27 15:55:29.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8d0ed184a0cf"
down_revision: Union[str, Sequence[str], None] = "f170e24fd09b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Switch mock_orders PK to composite (order_id, team_id) and update refund_requests FK."""
    op.drop_constraint("refund_requests_order_id_fkey", "refund_requests", type_="foreignkey")
    op.drop_constraint("mock_orders_pkey", "mock_orders", type_="primary")
    op.create_primary_key("mock_orders_pkey", "mock_orders", ["order_id", "team_id"])
    op.create_foreign_key(
        "refund_requests_order_team_fkey",
        "refund_requests",
        "mock_orders",
        ["order_id", "team_id"],
        ["order_id", "team_id"],
    )


def downgrade() -> None:
    """Restore global order_id PK on mock_orders."""
    op.drop_constraint("refund_requests_order_team_fkey", "refund_requests", type_="foreignkey")
    op.drop_constraint("mock_orders_pkey", "mock_orders", type_="primary")
    op.create_primary_key("mock_orders_pkey", "mock_orders", ["order_id"])
    op.create_foreign_key(
        "refund_requests_order_id_fkey",
        "refund_requests",
        "mock_orders",
        ["order_id"],
        ["order_id"],
    )
