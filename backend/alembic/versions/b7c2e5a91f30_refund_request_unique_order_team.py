"""refund_request_unique_order_team

Revision ID: b7c2e5a91f30
Revises: 8d0ed184a0cf
Create Date: 2026-12-27 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7c2e5a91f30"
down_revision: Union[str, Sequence[str], None] = "8d0ed184a0cf"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Enforce one refund request per (order_id, team_id) for idempotency."""
    op.create_unique_constraint(
        "uq_refund_request_order_team",
        "refund_requests",
        ["order_id", "team_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_refund_request_order_team", "refund_requests", type_="unique")
