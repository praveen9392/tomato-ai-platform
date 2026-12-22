from collections.abc import AsyncIterator
from typing import Protocol

from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse


class LLMProvider(Protocol):
    """Unified interface for all LLM provider adapters."""

    name: str
    default_model: str
    supported_models: tuple[str, ...]

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming chat completion request."""
        ...

    def stream_chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        """Yield OpenAI-compatible SSE chunks for a streaming chat completion."""
        ...
