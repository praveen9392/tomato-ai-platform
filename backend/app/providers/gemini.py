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


class GeminiProvider:
    """Adapter for Google Gemini REST API."""

    name = "gemini"
    default_model = "gemini-2.5-flash"
    supported_models: tuple[str, ...] = (
        "gemini-2.5-flash",
        "gemini-2.5-pro",
    )
    base_url = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str | None = None, timeout: float | None = None) -> None:
        if api_key is not None:
            self._api_key: str | None = api_key
        elif settings.GOOGLE_API_KEY is not None:
            self._api_key = settings.GOOGLE_API_KEY.get_secret_value()
        elif settings.GEMINI_API_KEY is not None:
            self._api_key = settings.GEMINI_API_KEY.get_secret_value()
        else:
            self._api_key = None
        self._timeout = (
            timeout if timeout is not None else max(float(settings.REQUEST_TIMEOUT_SECONDS), 60.0)
        )

    def _ensure_api_key(self) -> str:
        if settings.LLM_MODE != "real" or not settings.ALLOW_REAL_PROVIDER_CALLS:
            raise ProviderError(
                "Gemini real provider is disabled in mock mode",
                status_code=503,
            )
        if not self._api_key:
            raise ProviderError("GEMINI_API_KEY is not configured", status_code=503)
        return self._api_key

    def _build_payload(self, request: ChatCompletionRequest) -> dict[str, object]:
        contents: list[dict[str, object]] = []
        system_parts: list[dict[str, str]] = []

        for msg in request.messages:
            if msg.role == "system" and msg.content:
                system_parts.append({"text": msg.content})
                continue
            role = "model" if msg.role == "assistant" else "user"
            parts: list[dict[str, object]] = []
            if msg.content:
                parts.append({"text": msg.content})
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    try:
                        parsed_args = json.loads(tc.function.arguments or "{}")
                    except ValueError as exc:
                        raise ProviderError(
                            "Invalid JSON in tool call arguments", status_code=400
                        ) from exc
                    parts.append(
                        {
                            "functionCall": {
                                "name": tc.function.name,
                                "args": parsed_args,
                            }
                        }
                    )
            if parts:
                contents.append({"role": role, "parts": parts})

        payload: dict[str, object] = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
                **({"maxOutputTokens": request.max_tokens} if request.max_tokens else {}),
            },
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
        if request.tools:
            payload["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": tool.function.name,
                            "description": tool.function.description or "",
                            "parameters": tool.function.parameters,
                        }
                        for tool in request.tools
                    ]
                }
            ]
        return payload

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        """Send a chat completion request to Gemini and normalize the response."""
        api_key = self._ensure_api_key()
        model = model_override or (
            request.model if request.model in self.supported_models else self.default_model
        )
        url = f"{self.base_url}/{model}:generateContent"
        payload = self._build_payload(request)

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    url,
                    headers={"x-goog-api-key": api_key},
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise ProviderError("Gemini request timed out", status_code=504) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Gemini returned HTTP {exc.response.status_code}",
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Gemini transport error", status_code=502) from exc
        except ValueError as exc:
            raise ProviderError("Gemini returned malformed response", status_code=502) from exc

        try:
            return self._parse_response(data, model)
        except (ValueError, KeyError, AttributeError, TypeError, IndexError) as exc:
            raise ProviderError("Gemini returned malformed response", status_code=502) from exc

    def _parse_response(self, data: dict, model: str) -> ChatCompletionResponse:
        candidates = data.get("candidates", [])
        if not candidates:
            raise ProviderError("Gemini returned no candidates", status_code=502)

        parts = candidates[0].get("content", {}).get("parts", [])
        text_chunks: list[str] = []
        tool_calls: list[ToolCall] = []

        for part in parts:
            if "text" in part:
                text_chunks.append(part["text"])
            if "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append(
                    ToolCall(
                        id=f"call_{uuid.uuid4().hex[:12]}",
                        function=FunctionCall(
                            name=fc.get("name", ""),
                            arguments=json.dumps(fc.get("args", {})),
                        ),
                    )
                )

        usage_meta = data.get("usageMetadata", {})
        prompt_tokens = int(usage_meta.get("promptTokenCount", 0))
        completion_tokens = int(usage_meta.get("candidatesTokenCount", 0))

        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid.uuid4().hex[:16]}",
            created=int(time.time()),
            model=model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(
                        role="assistant",
                        content="\n".join(text_chunks) if text_chunks else None,
                        tool_calls=tool_calls or None,
                    ),
                    finish_reason="tool_calls" if tool_calls else "stop",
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
        """Yield OpenAI-compatible SSE chunks from Gemini."""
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
