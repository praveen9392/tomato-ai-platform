import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.exceptions import ProviderError
from app.models.real_provider_quota import RealProviderQuota
from app.providers.groq import GroqProvider
from app.providers.mock import MockProvider
from app.schemas.chat import ChatCompletionRequest, ChatMessage
from app.services.quota_service import reserve_real_provider_attempt
from app.services.resilience import CircuitBreaker, retry_async


@pytest.mark.asyncio
async def test_mock_provider_completion_and_tool_calls() -> None:
    """MockProvider returns deterministic text and tool-call responses."""
    provider = MockProvider(name="mock-google")
    req = ChatCompletionRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="check order 123")],
    )
    resp = await provider.chat_completion(req)
    assert resp.choices[0].message.content == "[mock:mock-google] check order 123"
    assert resp.usage.total_tokens > 0

    tool_req = ChatCompletionRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="refund 123")],
        tools=[{"type": "function", "function": {"name": "get_order"}}],
    )
    tool_resp = await provider.chat_completion(tool_req)
    assert tool_resp.choices[0].finish_reason == "tool_calls"
    assert tool_resp.choices[0].message.tool_calls is not None
    assert tool_resp.choices[0].message.tool_calls[0].function.name == "get_order"


@pytest.mark.asyncio
async def test_mock_provider_streaming_and_failures() -> None:
    """MockProvider streams SSE chunks and simulates 429/5xx/timeout/connection errors."""
    provider = MockProvider(name="mock-groq")
    req = ChatCompletionRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="hi")],
        stream=True,
    )
    chunks = [chunk async for chunk in provider.stream_chat_completion(req)]
    assert chunks[-1] == "data: [DONE]\n\n"
    assert len(chunks) >= 3

    for mode in ("429", "5xx", "timeout", "connection_error"):
        provider.simulated_failure = mode
        with pytest.raises(ProviderError):
            await provider.chat_completion(req)


@pytest.mark.asyncio
async def test_circuit_breaker_and_retry_async() -> None:
    """CircuitBreaker opens after threshold, recovers after timeout, and retry_async retries."""
    cb = CircuitBreaker(failure_threshold=2, recovery_seconds=0.05)
    assert cb.allow_request() is True
    cb.record_failure()
    assert cb.state == "closed"
    cb.record_failure()
    assert cb.state == "open"
    assert cb.allow_request() is False

    await asyncio.sleep(0.1)
    assert cb.allow_request() is True
    assert cb.state == "half_open"
    cb.record_success()
    assert cb.state == "closed"

    attempts = 0

    async def flaky() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise ProviderError("transient")
        return "ok"

    result = await retry_async(flaky, max_retries=2, base_delay=0.001)
    assert result == "ok"
    assert attempts == 2


@pytest.mark.asyncio
async def test_groq_provider_blocked_in_mock_mode() -> None:
    """GroqProvider refuses calls when LLM_MODE is mock."""
    provider = GroqProvider()
    req = ChatCompletionRequest(
        model="llama-3.1-8b-instant",
        messages=[ChatMessage(role="user", content="hello")],
    )
    with pytest.raises(ProviderError):
        await provider.chat_completion(req)


@pytest.mark.asyncio
async def test_global_quota_blocks_fourth_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Global PostgreSQL quota blocks any 4th real-provider attempt when cap=3."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "REAL_PROVIDER_CALL_LIMIT", 3)
    quota = RealProviderQuota(id=1, max_attempts=3, used_attempts=3)
    scalar_result = MagicMock()
    scalar_result.scalar_one_or_none.return_value = quota

    db = AsyncMock()
    db.execute.return_value = scalar_result

    with pytest.raises(ProviderError, match="limit \\(3\\) reached"):
        await reserve_real_provider_attempt(
            db,
            provider_name="groq",
            model_name="llama-3.1-8b-instant",
            request_id="req-4",
        )
