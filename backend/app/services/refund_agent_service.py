import json
import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ValidationError
from app.models.team import Team
from app.schemas.chat import (
    ChatCompletionRequest,
    ChatMessage,
    FunctionDefinition,
    ToolDefinition,
)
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
    if settings.LLM_MODE != "mock":
        raise ValidationError(
            "Refund agent is restricted to mock mode and cannot consume real-provider quota."
        )
    order = await refund_tools.get_order(db, team_id=team.id, order_id=order_id)
    eligibility = refund_tools.check_refund_eligibility(order, reason)
    decision_status = "approved" if bool(eligibility["eligible"]) else "rejected"
    refund_amount = float(str(eligibility["refund_amount_inr"]))
    resolution_note = str(eligibility["note"])

    tools = [
        ToolDefinition(
            type="function",
            function=FunctionDefinition(
                name="lookup_order",
                description="Look up a mock order by order_id",
                parameters={
                    "type": "object",
                    "properties": {"order_id": {"type": "string"}},
                    "required": ["order_id"],
                },
            ),
        ),
        ToolDefinition(
            type="function",
            function=FunctionDefinition(
                name="check_refund_eligibility",
                description="Check deterministic refund eligibility for an order and reason",
                parameters={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                    "required": ["order_id", "reason"],
                },
            ),
        ),
    ]
    base_messages = [
        ChatMessage(
            role="system",
            content=(
                "You are a concise customer support refund agent. "
                "Use tools to inspect the order and refund policy, then summarize the decision."
            ),
        ),
        ChatMessage(
            role="user",
            content=(
                f"Resolve refund for order {order.order_id}. Reason: {reason}. "
                f"Deterministic decision: status={decision_status}, "
                f"refund_amount_inr={refund_amount}, note={resolution_note}."
            ),
        ),
    ]
    chat_req = ChatCompletionRequest(model="auto", messages=base_messages, tools=tools)
    start = time.perf_counter()
    gw_resp = await gateway.chat_completion(
        team=team,
        request=chat_req,
        chaos_header=None,
        db=db,
        request_id=request_id,
    )

    # Agent tool loop: execute the model-requested tool, feed the result back
    # through the gateway, and obtain the final user-facing summary.
    first_message = gw_resp.choices[0].message
    if first_message.tool_calls:
        tool_call = first_message.tool_calls[0]
        tool_name = tool_call.function.name
        if tool_name == "lookup_order":
            tool_result: dict[str, object] = {
                "order_id": order.order_id,
                "item_name": order.item_name,
                "amount_inr": order.amount_inr,
                "status": order.status,
                "days_since_delivery": order.days_since_delivery,
                "is_perishable": order.is_perishable,
            }
        else:
            tool_result = {
                "order_id": order.order_id,
                "reason": reason,
                "eligible": bool(eligibility["eligible"]),
                "refund_amount_inr": refund_amount,
                "reason_code": eligibility["reason_code"],
                "note": resolution_note,
            }
        followup_req = ChatCompletionRequest(
            model="auto",
            messages=[
                *base_messages,
                first_message,
                ChatMessage(
                    role="tool",
                    tool_call_id=tool_call.id,
                    content=json.dumps(tool_result),
                ),
            ],
            tools=tools,
        )
        gw_resp = await gateway.chat_completion(
            team=team,
            request=followup_req,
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

    inferred_provider = (
        "groq"
        if any(k in gw_resp.model.lower() for k in ("gpt-oss", "llama", "mixtral"))
        else "gemini"
        if "gemini" in gw_resp.model.lower()
        else "mock"
    )
    provider_name = getattr(gw_resp, "provider", inferred_provider)
    observability_service.emit_trace(
        request_id=request_id or gw_resp.id,
        team_id=team.id,
        route="/v1/agents/refund/resolve",
        provider=provider_name,
        model=gw_resp.model,
        input_tokens=gw_resp.usage.prompt_tokens,
        output_tokens=gw_resp.usage.completion_tokens,
        estimated_cost_inr=float(getattr(gw_resp, "cost_inr", 0.0)),
        latency_ms=elapsed_ms,
        cache_hit=bool(getattr(gw_resp, "cache_hit", False)),
        fallback_used=bool(getattr(gw_resp, "fallback_used", False)),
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
