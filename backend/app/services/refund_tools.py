import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.refund import MockOrder, RefundRequest


async def get_order(db: AsyncSession, *, team_id: uuid.UUID, order_id: str) -> MockOrder:
    """Fetch a mock order scoped to a team."""
    order = (
        await db.execute(
            select(MockOrder).where(
                MockOrder.order_id == order_id,
                MockOrder.team_id == team_id,
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError(f"Order '{order_id}' not found for team '{team_id}'")
    return order


def get_refund_policy(is_perishable: bool) -> dict[str, object]:
    """Return deterministic refund policy rules."""
    if is_perishable:
        return {
            "category": "perishable",
            "max_days": 2,
            "full_refund_reasons": ["spoiled", "damaged", "wrong_item", "missing_item"],
        }
    return {
        "category": "non_perishable",
        "max_days": 14,
        "full_refund_reasons": [
            "damaged",
            "defective",
            "wrong_item",
            "missing_item",
            "changed_mind",
        ],
    }


def check_refund_eligibility(order: MockOrder, reason: str) -> dict[str, object]:
    """Deterministically evaluate whether an order is eligible for a refund."""
    policy = get_refund_policy(order.is_perishable)
    normalized_reason = reason.strip().lower().replace(" ", "_")

    if order.status == "cancelled":
        return {
            "eligible": True,
            "refund_amount_inr": order.amount_inr,
            "reason_code": "order_cancelled",
            "note": "Cancelled orders are eligible for a full refund.",
        }

    if order.status != "delivered":
        return {
            "eligible": False,
            "refund_amount_inr": 0.0,
            "reason_code": "not_delivered",
            "note": f"Order status is '{order.status}'; wait for delivery or cancel first.",
        }

    max_days = int(str(policy["max_days"]))
    if order.days_since_delivery > max_days:
        return {
            "eligible": False,
            "refund_amount_inr": 0.0,
            "reason_code": "window_expired",
            "note": (
                f"Delivered {order.days_since_delivery} days ago; "
                f"exceeds {max_days}-day {policy['category']} return window."
            ),
        }

    allowed_reasons: list[str] = policy["full_refund_reasons"]  # type: ignore[assignment]
    if any(r in normalized_reason for r in allowed_reasons):
        return {
            "eligible": True,
            "refund_amount_inr": order.amount_inr,
            "reason_code": "eligible_within_window",
            "note": f"Eligible for full refund under {policy['category']} policy.",
        }

    return {
        "eligible": False,
        "refund_amount_inr": 0.0,
        "reason_code": "ineligible_reason",
        "note": f"Reason '{reason}' is not covered under {policy['category']} refund policy.",
    }


async def create_refund_request(
    db: AsyncSession,
    *,
    order_id: str,
    team_id: uuid.UUID,
    reason: str,
    eligible: bool,
    refund_amount_inr: float,
    resolution_note: str,
) -> RefundRequest:
    """Persist a refund request decision idempotently in the mock refunds database."""
    existing = (
        await db.execute(
            select(RefundRequest).where(
                RefundRequest.order_id == order_id,
                RefundRequest.team_id == team_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    req = RefundRequest(
        order_id=order_id,
        team_id=team_id,
        reason=reason,
        status="approved" if eligible else "rejected",
        refund_amount_inr=refund_amount_inr,
        resolution_note=resolution_note,
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)
    return req
