import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse

from app.core.exceptions import AppBaseException
from app.models.team import Team
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.authentication import get_current_team
from app.services.gateway_service import GatewayService
from app.services.routing_service import parse_chaos_header

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["Gateway"])


def get_gateway_service() -> GatewayService:
    """Dependency provider for GatewayService."""
    return GatewayService()


@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    request: ChatCompletionRequest,
    team: Team = Depends(get_current_team),
    x_tomato_chaos: str | None = Header(default=None, alias="X-Tomato-Chaos"),
    gateway: GatewayService = Depends(get_gateway_service),
) -> ChatCompletionResponse | StreamingResponse:
    """OpenAI-compatible chat completions endpoint with streaming and tool support."""
    try:
        logger.info("POST /v1/chat/completions started team=%s model=%s", team.name, request.model)
        chaos_provider = parse_chaos_header(x_tomato_chaos)
        if request.stream:
            stream = gateway.stream_chat_completion(
                request=request,
                team=team,
                chaos_provider=chaos_provider,
            )
            return StreamingResponse(stream, media_type="text/event-stream")

        return await gateway.execute_chat_completion(
            request=request,
            team=team,
            chaos_provider=chaos_provider,
        )
    except AppBaseException:
        logger.info("Centralized exception detected; passing to global handler")
        raise
    except Exception as exc:
        logger.error("Non-centralized error in API layer", exc_info=exc)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred in the API layer",
        ) from exc
