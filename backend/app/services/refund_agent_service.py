import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.team import Team
from app.schemas.chat import ChatCompletionRequest, ChatMessage
from app.services import observability_service, refund_tools
from app.services.gateway_service import GatewayService


async def resolve_refund_case(
    db: AsyncSession,
    *,
    team: Team,
    gateway: GatewayService,
    order_id: str,
    reason: str,
    request_id: str | None = None,
) -> dict[str, object]:
    """Resolve a refund request using deterministic tools and the LLM gateway."""
    order = await refund_tools.get_order(db, team_id=team.id, order_id=order_id)
    eligibility = refund_tools.check_refund_eligibility(order, reason)
    decision_status = "approved" if bool(eligibility["eligible"]) else "rejected"
    refund_amount = float(str(eligibility["refund_amount_inr"]))
    resolution_note = str(eligibility["note"])

    chat_req = ChatCompletionRequest(
        model="mock-fast",
        messages=[
            ChatMessage(
                role="system",
                content=(
                    "You are a concise customer support refund agent. "
                    "Summarize the deterministic refund decision clearly."
                ),
            ),
            ChatMessage(
                role="user",
                content=(
                    f"Order {order.order_id} ({order.item_name}, INR {order.amount_inr}): "
                    f"status={decision_status}, "
                    f"refund_amount_inr={refund_amount}, "
                    f"note={resolution_note}"
                ),
            ),
        ],
    )
    start = time.perf_counter()
    gw_resp = await gateway.chat_completion(
        team=team,
        request=chat_req,
        chaos_header=None,
        db=db,
        request_id=request_id,
    )
    elapsed_ms = round((time.perf_counter() - start) * 1000, 3)

    refund_req = await refund_tools.create_refund_request(
        db,
        order_id=order.order_id,
        team_id=team.id,
        reason=reason,
        eligible=bool(eligibility["eligible"]),
        refund_amount_inr=refund_amount,
        resolution_note=resolution_note,
    )

    provider_name = getattr(gw_resp, "provider", "mock")
    observability_service.emit_trace(
        request_id=request_id or gw_resp.id,
        team_id=team.id,
        route="/v1/agents/refund/resolve",
        provider=provider_name,
        model=gw_resp.model,
        input_tokens=gw_resp.usage.prompt_tokens,
        output_tokens=gw_resp.usage.completion_tokens,
        estimated_cost_inr=getattr(gw_resp, "cost_inr", 0.0),
        latency_ms=elapsed_ms,
        cache_hit=getattr(gw_resp, "cache_hit", False),
        fallback_used=getattr(gw_resp, "fallback_used", False),
        status="success",
        prompt_preview=f"refund_agent order={order.order_id} status={refund_req.status}",
    )

    return {
        "refund_request_id": refund_req.id,
        "order_id": order.order_id,
        "status": refund_req.status,
        "refund_amount_inr": refund_req.refund_amount_inr,
        "resolution_note": refund_req.resolution_note,
        "agent_message": gw_resp.choices[0].message.content,
        "gateway_provider": provider_name,
        "gateway_model": gw_resp.model,
    }
