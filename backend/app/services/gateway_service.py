import logging
from collections.abc import AsyncIterator

from app.core.exceptions import (
    NoAvailableProviderError,
    PolicyViolationError,
    ProviderError,
)
from app.models.team import Team
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.routing_service import RoutingService

logger = logging.getLogger(__name__)


class GatewayService:
    """Coordinates policy checks, routing, chaos simulation, and provider fallback."""

    def __init__(self, routing_service: RoutingService | None = None) -> None:
        self._routing = routing_service or RoutingService()

    def _check_blocked_topics(self, request: ChatCompletionRequest, team: Team) -> None:
        if not team.blocked_topics:
            return
        combined = " ".join(msg.content.lower() for msg in request.messages if msg.content)
        for topic in team.blocked_topics:
            if topic.lower() in combined:
                raise PolicyViolationError(f"Request violates blocked topic policy: {topic}")

    async def execute_chat_completion(
        self,
        request: ChatCompletionRequest,
        team: Team,
        chaos_provider: str | None = None,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming chat completion with automatic provider fallback."""
        self._check_blocked_topics(request, team)
        candidates = self._routing.select_candidates(request.model, team.routing_policy)

        for provider, model_name in candidates:
            if chaos_provider and provider.name == chaos_provider:
                logger.warning("chaos_provider_skipped provider=%s", provider.name)
                continue
            try:
                return await provider.chat_completion(request, model_override=model_name)
            except ProviderError as exc:
                logger.warning(
                    "provider_failed_fallback provider=%s",
                    provider.name,
                    exc_info=exc,
                )

        raise NoAvailableProviderError("All candidate LLM providers failed or were skipped")

    async def stream_chat_completion(
        self,
        request: ChatCompletionRequest,
        team: Team,
        chaos_provider: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream OpenAI-compatible SSE chunks with automatic provider fallback."""
        self._check_blocked_topics(request, team)
        candidates = self._routing.select_candidates(request.model, team.routing_policy)

        for provider, model_name in candidates:
            if chaos_provider and provider.name == chaos_provider:
                logger.warning("chaos_provider_skipped provider=%s", provider.name)
                continue
            try:
                async for chunk in provider.stream_chat_completion(
                    request, model_override=model_name
                ):
                    yield chunk
                return
            except ProviderError as exc:
                logger.warning(
                    "provider_stream_failed_fallback provider=%s",
                    provider.name,
                    exc_info=exc,
                )

        raise NoAvailableProviderError("All candidate LLM providers failed or were skipped")
