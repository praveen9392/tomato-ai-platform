import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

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


class GroqProvider:
    """Adapter for Groq OpenAI-compatible Chat Completions API."""

    name = "groq"
    default_model = "openai/gpt-oss-120b"
    supported_models: tuple[str, ...] = (
        "openai/gpt-oss-120b",
        "llama-3.3-70b-versatile",
    )
    base_url = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str | None = None, timeout: float | None = None) -> None:
        if api_key is not None:
            self._api_key: str | None = api_key
        elif settings.GROQ_API_KEY is not None:
            self._api_key = settings.GROQ_API_KEY.get_secret_value()
        else:
            self._api_key = None
        self._timeout = timeout if timeout is not None else settings.REQUEST_TIMEOUT_SECONDS

    def _ensure_real_mode_enabled(self) -> str:
        if settings.LLM_MODE != "real" or not settings.ALLOW_REAL_PROVIDER_CALLS:
            raise ProviderError(
                "Groq real provider is disabled in mock mode",
                status_code=503,
            )
        if not self._api_key:
            raise ProviderError("GROQ_API_KEY is not configured", status_code=503)
        return self._api_key

    def _build_payload(self, request: ChatCompletionRequest, model: str) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": model,
            "messages": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "temperature": request.temperature,
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.tools:
            payload["tools"] = [tool.model_dump(exclude_none=True) for tool in request.tools]
        if request.tool_choice is not None:
            payload["tool_choice"] = request.tool_choice
        return payload

    def _parse_response(self, data: dict[str, Any], model: str) -> ChatCompletionResponse:
        choices_raw: list[dict[str, Any]] = data.get("choices") or []
        parsed_choices: list[ChatChoice] = []
        for idx, choice in enumerate(choices_raw):
            msg: dict[str, Any] = choice.get("message") or {}
            raw_tcs: list[dict[str, Any]] = msg.get("tool_calls") or []
            tool_calls = [
                ToolCall(
                    id=str(tc.get("id") or f"call_{uuid.uuid4().hex[:12]}"),
                    type="function",
                    function=FunctionCall(
                        name=str((tc.get("function") or {}).get("name") or ""),
                        arguments=str((tc.get("function") or {}).get("arguments") or "{}"),
                    ),
                )
                for tc in raw_tcs
            ] or None
            parsed_choices.append(
                ChatChoice(
                    index=int(choice.get("index", idx)),
                    message=ChatMessage(
                        role="assistant",
                        content=msg.get("content"),
                        tool_calls=tool_calls,
                    ),
                    finish_reason=str(choice.get("finish_reason") or "stop"),
                )
            )
        usage_raw: dict[str, Any] = data.get("usage") or {}
        return ChatCompletionResponse(
            id=str(data.get("id") or f"chatcmpl-{uuid.uuid4().hex[:16]}"),
            created=int(data.get("created") or time.time()),
            model=model,
            choices=parsed_choices,
            usage=UsageInfo(
                prompt_tokens=int(usage_raw.get("prompt_tokens", 0)),
                completion_tokens=int(usage_raw.get("completion_tokens", 0)),
                total_tokens=int(usage_raw.get("total_tokens", 0)),
            ),
        )

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        """Execute a Groq chat completion when real mode is explicitly enabled."""
        api_key = self._ensure_real_mode_enabled()
        model = model_override or (
            request.model if request.model in self.supported_models else self.default_model
        )
        payload = self._build_payload(request, model)
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    self.base_url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise ProviderError("Groq request timed out", status_code=504) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Groq returned HTTP {exc.response.status_code}",
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Groq connection error", status_code=502) from exc
        except ValueError as exc:
            raise ProviderError("Groq returned malformed response", status_code=502) from exc
        try:
            return self._parse_response(data, model)
        except (ValueError, KeyError, AttributeError, TypeError, IndexError) as exc:
            raise ProviderError("Groq returned malformed response", status_code=502) from exc

    async def stream_chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream Groq chat completion as OpenAI-compatible SSE chunks."""
        response = await self.chat_completion(request, model_override=model_override)
        if not response.choices:
            raise ProviderError("Groq returned empty choices", status_code=502)
        content = response.choices[0].message.content or ""
        chunk = {
            "id": response.id,
            "object": "chat.completion.chunk",
            "created": response.created,
            "model": response.model,
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": content},
                    "finish_reason": None,
                }
            ],
        }
        yield f"data: {json.dumps(chunk)}\n\n"
        done_chunk = {
            "id": response.id,
            "object": "chat.completion.chunk",
            "created": response.created,
            "model": response.model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }
        yield f"data: {json.dumps(done_chunk)}\n\n"
        yield "data: [DONE]\n\n"
