from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.team import Team
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.authentication import get_current_team
from app.services.gateway_service import GatewayService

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
    if payload.stream:
        provider, model_name, call_record = await gateway.prepare_stream(
            team=team,
            request=payload,
            chaos_header=x_tomato_chaos,
            db=db,
            request_id=req_id,
        )
        return StreamingResponse(
            gateway.stream_chat_completion(
                provider,
                model_name,
                payload,
                db=db,
                call_record=call_record,
            ),
            media_type="text/event-stream",
        )
    return await gateway.chat_completion(
        team=team,
        request=payload,
        chaos_header=x_tomato_chaos,
        db=db,
        request_id=req_id,
    )
