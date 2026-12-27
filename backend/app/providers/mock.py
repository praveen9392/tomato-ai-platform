import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from app.core.exceptions import ProviderError
from app.schemas.chat import (
    ChatChoice,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    FunctionCall,
    ToolCall,
    UsageInfo,
)


class MockProvider:
    """Deterministic mock provider for offline development, tests, and chaos."""

    def __init__(
        self,
        name: str = "mock",
        default_model: str = "mock-gpt-4o-mini",
        supported_models: tuple[str, ...] | None = None,
    ) -> None:
        self.name = name
        self.default_model = default_model
        self.supported_models: tuple[str, ...] = supported_models or (
            default_model,
            "mock-fast",
            "mock-quality",
        )
        self.simulated_failure: str | None = None

    def _check_simulated_failure(self) -> None:
        if self.simulated_failure == "429":
            raise ProviderError(f"Mock {self.name} simulated 429 rate limit")
        if self.simulated_failure == "5xx":
            raise ProviderError(f"Mock {self.name} simulated 503 upstream error")
        if self.simulated_failure == "timeout":
            raise ProviderError(f"Mock {self.name} simulated timeout")
        if self.simulated_failure == "connection_error":
            raise ProviderError(f"Mock {self.name} simulated connection error")

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        """Return a deterministic OpenAI-compatible mock response."""
        self._check_simulated_failure()
        model = model_override or (self.default_model if request.model == "auto" else request.model)
        last_user = next(
            (m.content or "" for m in reversed(request.messages) if m.role == "user"),
            "",
        )

        tool_calls = None
        content: str | None = f"[mock:{self.name}] {last_user}".strip()
        finish_reason = "stop"

        if request.tools and not any(m.role == "tool" for m in request.messages):
            first_tool = request.tools[0]
            tool_name = first_tool.function.name
            tool_calls = [
                ToolCall(
                    id=f"call_{uuid.uuid4().hex[:12]}",
                    type="function",
                    function=FunctionCall(
                        name=tool_name,
                        arguments=json.dumps({"query": last_user}),
                    ),
                )
            ]
            content = None
            finish_reason = "tool_calls"

        prompt_tokens = max(1, len(last_user.split()) * 2)
        completion_tokens = 12
        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid.uuid4().hex[:16]}",
            created=int(datetime.now(UTC).timestamp()),
            model=model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(
                        role="assistant",
                        content=content,
                        tool_calls=tool_calls,
                    ),
                    finish_reason=finish_reason,
                )
            ],
            usage=UsageInfo(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )

    async def stream_chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        """Yield deterministic OpenAI-compatible SSE chunks."""
        self._check_simulated_failure()
        model = model_override or (self.default_model if request.model == "auto" else request.model)
        chunk_id = f"chatcmpl-{uuid.uuid4().hex[:16]}"
        created = int(datetime.now(UTC).timestamp())

        for token in ["Hello", " from", f" {self.name}", " mock", "."]:
            payload = {
                "id": chunk_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "delta": {"content": token},
                        "finish_reason": None,
                    }
                ],
            }
            yield f"data: {json.dumps(payload)}\n\n"

        done_payload = {
            "id": chunk_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }
        yield f"data: {json.dumps(done_payload)}\n\n"
        yield "data: [DONE]\n\n"
