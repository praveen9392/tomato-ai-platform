import uuid

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.gateway import get_gateway_service
from app.db.session import get_db
from app.models.refund import MockOrder
from app.models.team import Team
from app.services import refund_agent_service, refund_tools
from app.services.authentication import get_current_team
from app.services.gateway_service import GatewayService

router = APIRouter(prefix="/v1/agents/refund", tags=["Refund Agent"])


class RefundResolveRequest(BaseModel):
    order_id: str = Field(..., min_length=1, max_length=64)
    reason: str = Field(..., min_length=1, max_length=500)


class RefundResolveResponse(BaseModel):
    refund_request_id: int
    order_id: str
    status: str
    refund_amount_inr: float
    resolution_note: str
    agent_message: str
    gateway_provider: str
    gateway_model: str


class MockOrderResponse(BaseModel):
    order_id: str
    team_id: uuid.UUID
    customer_name: str
    item_name: str
    amount_inr: float
    status: str
    days_since_delivery: int
    is_perishable: bool


@router.post("/resolve", response_model=RefundResolveResponse, status_code=status.HTTP_200_OK)
async def resolve_refund(
    payload: RefundResolveRequest,
    request: Request,
    team: Team = Depends(get_current_team),
    gateway: GatewayService = Depends(get_gateway_service),
    db: AsyncSession = Depends(get_db),
) -> RefundResolveResponse:
    """Resolve a refund case using deterministic tools and the LLM gateway."""
    req_id = getattr(request.state, "request_id", None)
    result = await refund_agent_service.resolve_refund_case(
        db,
        team=team,
        gateway=gateway,
        order_id=payload.order_id,
        reason=payload.reason,
        request_id=req_id,
    )
    return RefundResolveResponse(**result)


@router.post("/orders/seed", status_code=status.HTTP_201_CREATED)
async def seed_demo_orders(
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> dict[str, list[str]]:
    """Seed representative mock orders for the authenticated team."""
    demo_orders = [
        MockOrder(
            order_id="ORD-100",
            team_id=team.id,
            customer_name="Asha",
            item_name="Organic Tomatoes",
            amount_inr=180.0,
            status="delivered",
            days_since_delivery=1,
            is_perishable=True,
        ),
        MockOrder(
            order_id="ORD-101",
            team_id=team.id,
            customer_name="Ravi",
            item_name="Ceramic Bowl",
            amount_inr=450.0,
            status="delivered",
            days_since_delivery=20,
            is_perishable=False,
        ),
    ]
    seeded: list[str] = []
    for order in demo_orders:
        existing = (
            await db.execute(
                select(MockOrder).where(
                    MockOrder.team_id == team.id,
                    MockOrder.order_id == order.order_id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(order)
            seeded.append(order.order_id)
    await db.commit()
    return {"seeded_orders": seeded}


@router.get("/orders/{order_id}", response_model=MockOrderResponse)
async def get_mock_order(
    order_id: str,
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> MockOrderResponse:
    """Inspect a mock order for the authenticated team."""
    order = await refund_tools.get_order(db, team_id=team.id, order_id=order_id)
    return MockOrderResponse(
        order_id=order.order_id,
        team_id=order.team_id,
        customer_name=order.customer_name,
        item_name=order.item_name,
        amount_inr=order.amount_inr,
        status=order.status,
        days_since_delivery=order.days_since_delivery,
        is_perishable=order.is_perishable,
    )
