import json
import logging
import time
import uuid
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings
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

logger = logging.getLogger(__name__)


class MistralProvider:
    """Adapter for Mistral AI Chat Completions API."""

    name = "mistral"
    default_model = "mistral-small-latest"
    supported_models = ("mistral-small-latest", "mistral-medium-latest", "mistral-large-latest")
    base_url = "https://api.mistral.ai/v1/chat/completions"

    def __init__(self, api_key: str | None = None, timeout: float | None = None) -> None:
        if api_key is not None:
            self._api_key: str | None = api_key
        elif settings.MISTRAL_API_KEY is not None:
            self._api_key = settings.MISTRAL_API_KEY.get_secret_value()
        else:
            self._api_key = None
        self._timeout = timeout if timeout is not None else settings.REQUEST_TIMEOUT_SECONDS

    def _ensure_api_key(self) -> str:
        if settings.LLM_MODE != "real" or not settings.ALLOW_REAL_PROVIDER_CALLS:
            raise ProviderError(
                "Mistral real provider is disabled in mock mode",
                status_code=503,
            )
        if not self._api_key:
            raise ProviderError("MISTRAL_API_KEY is not configured", status_code=503)
        return self._api_key

    def _build_payload(
        self,
        request: ChatCompletionRequest,
        model: str,
        *,
        stream: bool = False,
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": model,
            "messages": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "temperature": request.temperature,
            "stream": stream,
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.tools:
            payload["tools"] = [tool.model_dump() for tool in request.tools]
        if request.tool_choice is not None:
            payload["tool_choice"] = request.tool_choice
        return payload

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        """Send a chat completion request to Mistral and normalize the response."""
        api_key = self._ensure_api_key()
        model = model_override or (
            request.model if request.model in self.supported_models else self.default_model
        )
        payload = self._build_payload(request, model, stream=False)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(self.base_url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise ProviderError("Mistral request timed out", status_code=504) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Mistral returned HTTP {exc.response.status_code}",
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Mistral transport error", status_code=502) from exc
        except ValueError as exc:
            raise ProviderError("Mistral returned malformed response", status_code=502) from exc

        try:
            return self._parse_response(data, model)
        except (ValueError, KeyError, AttributeError, TypeError, IndexError) as exc:
            raise ProviderError("Mistral returned malformed response", status_code=502) from exc

    def _parse_response(self, data: dict, model: str) -> ChatCompletionResponse:
        choices_data = data.get("choices", [])
        if not choices_data:
            raise ProviderError("Mistral returned no choices", status_code=502)

        first = choices_data[0]
        raw_msg = first.get("message", {})
        raw_tool_calls = raw_msg.get("tool_calls") or []
        tool_calls = [
            ToolCall(
                id=tc.get("id", f"call_{uuid.uuid4().hex[:12]}"),
                function=FunctionCall(
                    name=tc.get("function", {}).get("name", ""),
                    arguments=tc.get("function", {}).get("arguments", "{}"),
                ),
            )
            for tc in raw_tool_calls
        ]

        usage = data.get("usage", {})
        return ChatCompletionResponse(
            id=data.get("id", f"chatcmpl-{uuid.uuid4().hex[:16]}"),
            created=int(data.get("created", time.time())),
            model=data.get("model", model),
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(
                        role="assistant",
                        content=raw_msg.get("content"),
                        tool_calls=tool_calls or None,
                    ),
                    finish_reason=first.get("finish_reason", "stop"),
                )
            ],
            usage=UsageInfo(
                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                completion_tokens=int(usage.get("completion_tokens", 0)),
                total_tokens=int(usage.get("total_tokens", 0)),
            ),
        )

    async def stream_chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        """Yield OpenAI-compatible SSE chunks from Mistral."""
        completion = await self.chat_completion(request, model_override=model_override)
        choice = completion.choices[0]
        chunk_id = completion.id
        created = completion.created

        delta: dict[str, object] = {"role": "assistant"}
        if choice.message.content:
            delta["content"] = choice.message.content
        if choice.message.tool_calls:
            delta["tool_calls"] = [tc.model_dump() for tc in choice.message.tool_calls]

        first_chunk = {
            "id": chunk_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": completion.model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        }
        yield f"data: {json.dumps(first_chunk)}\n\n"

        final_chunk = {
            "id": chunk_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": completion.model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": choice.finish_reason}],
        }
        yield f"data: {json.dumps(final_chunk)}\n\n"
        yield "data: [DONE]\n\n"
