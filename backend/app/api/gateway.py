import time

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppBaseException
from app.db.session import get_db
from app.models.team import Team
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services import observability_service
from app.services.authentication import get_current_team
from app.services.gateway_service import GatewayService
from app.services.governance_service import estimate_cost_inr

router = APIRouter(prefix="/v1", tags=["gateway"])


def get_gateway_service(request: Request) -> GatewayService:
    """Provide a shared GatewayService instance from app.state."""
    svc: GatewayService | None = getattr(request.app.state, "gateway_service", None)
    if svc is None:
        svc = GatewayService()
        request.app.state.gateway_service = svc
    return svc


@router.post("/chat/completions", response_model=None)
async def create_chat_completion(
    payload: ChatCompletionRequest,
    request: Request,
    team: Team = Depends(get_current_team),
    gateway: GatewayService = Depends(get_gateway_service),
    db: AsyncSession = Depends(get_db),
    x_tomato_chaos: str | None = Header(default=None, alias="X-Tomato-Chaos"),
) -> ChatCompletionResponse | StreamingResponse:
    """OpenAI-compatible chat completions endpoint (non-streaming and SSE)."""
    req_id = getattr(request.state, "request_id", None)
    api_key_id = getattr(request.state, "api_key_id", None)
    if payload.stream:
        provider, model_name, call_record, sanitized_payload = await gateway.prepare_stream(
            team=team,
            request=payload,
            chaos_header=x_tomato_chaos,
            db=db,
            request_id=req_id,
            api_key_id=api_key_id,
        )
        return StreamingResponse(
            gateway.stream_chat_completion(
                provider,
                model_name,
                sanitized_payload,
                db=db,
                call_record=call_record,
                team=team,
                api_key_id=api_key_id,
                request_id=req_id,
            ),
            media_type="text/event-stream",
        )
    prompt_preview = payload.messages[-1].content if payload.messages else None
    start = time.perf_counter()
    try:
        resp = await gateway.chat_completion(
            team=team,
            request=payload,
            chaos_header=x_tomato_chaos,
            db=db,
            request_id=req_id,
            api_key_id=api_key_id,
        )
    except AppBaseException as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 3)
        observability_service.emit_trace(
            request_id=req_id or "err",
            team_id=team.id,
            route="/v1/chat/completions",
            provider=getattr(exc, "provider", "gateway"),
            model=payload.model,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_inr=0.0,
            latency_ms=elapsed_ms,
            status="error",
            error_category=exc.code,
            prompt_preview=prompt_preview,
        )
        raise

    elapsed_ms = round((time.perf_counter() - start) * 1000, 3)
    inferred_provider = (
        "groq"
        if any(k in resp.model.lower() for k in ("gpt-oss", "llama", "mixtral"))
        else "gemini"
        if "gemini" in resp.model.lower()
        else "mock"
    )
    cost_inr = getattr(resp, "cost_inr", 0.0)
    if not cost_inr and resp.usage.total_tokens > 0:
        cost_inr = estimate_cost_inr(inferred_provider, resp.usage.total_tokens)
    observability_service.emit_trace(
        request_id=req_id or resp.id,
        team_id=team.id,
        route="/v1/chat/completions",
        provider=getattr(resp, "provider", inferred_provider),
        model=resp.model,
        input_tokens=resp.usage.prompt_tokens,
        output_tokens=resp.usage.completion_tokens,
        estimated_cost_inr=cost_inr,
        latency_ms=elapsed_ms,
        cache_hit=bool(getattr(resp, "cache_hit", False)),
        fallback_used=bool(getattr(resp, "fallback_used", False)),
        retry_count=int(getattr(resp, "retry_count", 0)),
        status="success",
        prompt_preview=prompt_preview,
    )
    return resp


@router.get("/cache/metrics")
async def get_cache_metrics(
    team: Team = Depends(get_current_team),
    gateway: GatewayService = Depends(get_gateway_service),
) -> dict[str, float | int]:
    """Return semantic cache hit/miss metrics."""
    return gateway.cache_metrics(team_id=team.id)
