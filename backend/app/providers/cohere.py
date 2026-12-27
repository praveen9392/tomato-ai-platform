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


class CohereProvider:
    """Adapter for Cohere OpenAI-compatible Chat Completions API."""

    name = "cohere"
    default_model = "command-a-03-2025"
    supported_models: tuple[str, ...] = (
        "command-a-03-2025",
        "command-r-plus-08-2024",
        "command-r-08-2024",
    )
    base_url = "https://api.cohere.ai/compatibility/v1/chat/completions"

    def __init__(self, api_key: str | None = None, timeout: float | None = None) -> None:
        if api_key is not None:
            self._api_key: str | None = api_key
        elif settings.COHERE_API_KEY is not None:
            self._api_key = settings.COHERE_API_KEY.get_secret_value()
        else:
            self._api_key = None
        self._timeout = (
            timeout if timeout is not None else max(float(settings.REQUEST_TIMEOUT_SECONDS), 60.0)
        )

    def _ensure_api_key(self) -> str:
        if settings.LLM_MODE != "real" or not settings.ALLOW_REAL_PROVIDER_CALLS:
            raise ProviderError(
                "Cohere real provider is disabled in mock mode",
                status_code=503,
            )
        if not self._api_key:
            raise ProviderError("COHERE_API_KEY is not configured", status_code=503)
        return self._api_key

    def _build_payload(
        self,
        request: ChatCompletionRequest,
        model: str,
        *,
        stream: bool = False,
    ) -> dict[str, object]:
        messages: list[dict[str, object]] = []
        for msg in request.messages:
            item: dict[str, object] = {"role": msg.role}
            if msg.content is not None:
                item["content"] = msg.content
            if msg.name is not None:
                item["name"] = msg.name
            if msg.tool_call_id is not None:
                item["tool_call_id"] = msg.tool_call_id
            if msg.tool_calls is not None:
                item["tool_calls"] = [tc.model_dump() for tc in msg.tool_calls]
            messages.append(item)

        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "stream": stream,
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.tools:
            payload["tools"] = [t.model_dump() for t in request.tools]
        return payload

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming chat completion against Cohere."""
        api_key = self._ensure_api_key()
        model = (
            model_override
            if model_override in self.supported_models
            else (request.model if request.model in self.supported_models else self.default_model)
        )
        payload = self._build_payload(request, model, stream=False)

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            try:
                resp = await client.post(
                    self.base_url,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
            except httpx.TimeoutException as exc:
                raise ProviderError("Cohere request timed out", status_code=504) from exc
            except httpx.HTTPError as exc:
                raise ProviderError(f"Cohere transport error: {exc}", status_code=502) from exc

        if resp.status_code >= 400:
            raise ProviderError(
                f"Cohere returned HTTP {resp.status_code}",
                status_code=resp.status_code,
            )

        data = resp.json()
        choices_raw = data.get("choices") or []
        first = choices_raw[0] if choices_raw else {}
        msg_raw = first.get("message") or {}

        tool_calls: list[ToolCall] | None = None
        if msg_raw.get("tool_calls"):
            tool_calls = [
                ToolCall(
                    id=tc.get("id", f"call_{uuid.uuid4().hex[:8]}"),
                    type=tc.get("type", "function"),
                    function=FunctionCall(
                        name=tc["function"]["name"],
                        arguments=tc["function"]["arguments"],
                    ),
                )
                for tc in msg_raw["tool_calls"]
            ]

        usage_raw = data.get("usage") or {}
        prompt_tokens = int(usage_raw.get("prompt_tokens", 0))
        completion_tokens = int(usage_raw.get("completion_tokens", 0))
        total_tokens = int(usage_raw.get("total_tokens", prompt_tokens + completion_tokens))

        return ChatCompletionResponse(
            id=data.get("id", f"chatcmpl-{uuid.uuid4().hex[:12]}"),
            created=int(data.get("created", time.time())),
            model=data.get("model", model),
            provider=self.name,
            choices=[
                ChatChoice(
                    index=int(first.get("index", 0)),
                    message=ChatMessage(
                        role=msg_raw.get("role", "assistant"),
                        content=msg_raw.get("content"),
                        tool_calls=tool_calls,
                    ),
                    finish_reason=first.get("finish_reason", "stop"),
                )
            ],
            usage=UsageInfo(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            ),
        )

    async def stream_chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream SSE chunks from Cohere."""
        api_key = self._ensure_api_key()
        model = (
            model_override
            if model_override in self.supported_models
            else (request.model if request.model in self.supported_models else self.default_model)
        )
        payload = self._build_payload(request, model, stream=True)

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            try:
                async with client.stream(
                    "POST",
                    self.base_url,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                ) as resp:
                    if resp.status_code >= 400:
                        raise ProviderError(
                            f"Cohere stream returned HTTP {resp.status_code}",
                            status_code=resp.status_code,
                        )
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        chunk_data = line[6:].strip()
                        if chunk_data == "[DONE]":
                            yield "data: [DONE]\n\n"
                            return
                        try:
                            parsed = json.loads(chunk_data)
                            parsed["provider"] = self.name
                            yield f"data: {json.dumps(parsed)}\n\n"
                        except json.JSONDecodeError:
                            yield f"data: {chunk_data}\n\n"
            except httpx.TimeoutException as exc:
                raise ProviderError("Cohere stream timed out", status_code=504) from exc
            except httpx.HTTPError as exc:
                raise ProviderError(f"Cohere stream error: {exc}", status_code=502) from exc
