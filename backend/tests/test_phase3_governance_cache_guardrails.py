import json
import logging
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.gateway import get_gateway_service
from app.core.config import settings
from app.core.exceptions import (
    OutputValidationError,
    PolicyViolationError,
    RateLimitOrBudgetError,
)
from app.db.session import get_db
from app.main import app
from app.models.team import Team
from app.models.usage_record import UsageRecord
from app.schemas.chat import (
    ChatChoice,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    UsageInfo,
)
from app.services.authentication import get_current_team
from app.services.gateway_service import GatewayService
from app.services.governance_service import (
    SlidingWindowRateLimiter,
    check_team_budgets,
    record_usage,
)
from app.services.guardrails_service import (
    check_blocked_topics,
    redact_pii,
    validate_or_repair_response,
)
from app.services.routing_service import RoutingService
from app.services.semantic_cache import SemanticCacheService


class _StubProvider:
    def __init__(self, content: str = "ok") -> None:
        self.name = "mock"
        self.default_model = "mock-model"
        self.supported_models = ("mock-model",)
        self.received_prompts: list[str] = []
        self._content = content

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        for msg in request.messages:
            if msg.content:
                self.received_prompts.append(msg.content)
        return ChatCompletionResponse(
            id="chatcmpl-phase3",
            created=1700000000,
            model=model_override or self.default_model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=self._content),
                    finish_reason="stop",
                )
            ],
            usage=UsageInfo(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )


def _make_team(
    *,
    team_id: uuid.UUID | None = None,
    rpm_limit: int = 60,
    token_budget: int = 100000,
    budget_inr: float = 500.0,
    blocked_topics: list[str] | None = None,
) -> Team:
    return Team(
        id=team_id or uuid.uuid4(),
        name="Phase 3 Test Team",
        rpm_limit=rpm_limit,
        token_budget=token_budget,
        budget_inr=budget_inr,
        blocked_topics=blocked_topics or [],
    )


def _make_response(content: str) -> ChatCompletionResponse:
    return ChatCompletionResponse(
        id="chatcmpl-test",
        created=1700000000,
        model="mock-model",
        choices=[
            ChatChoice(
                index=0,
                message=ChatMessage(role="assistant", content=content),
                finish_reason="stop",
            )
        ],
        usage=UsageInfo(prompt_tokens=5, completion_tokens=5, total_tokens=10),
    )


# ---------------------------------------------------------------------------
# 1. Per-key RPM limit -> clear 429
# ---------------------------------------------------------------------------


def test_per_key_rpm_limit_raises_429() -> None:
    limiter = SlidingWindowRateLimiter(window_seconds=60.0)
    limiter.check_and_record("key-1", rpm_limit=2)
    limiter.check_and_record("key-1", rpm_limit=2)

    with pytest.raises(RateLimitOrBudgetError) as exc_info:
        limiter.check_and_record("key-1", rpm_limit=2)

    assert exc_info.value.status_code == 429
    assert "Rate limit exceeded" in exc_info.value.message


def test_gateway_endpoint_rpm_limit_returns_429() -> None:
    team = _make_team(rpm_limit=1)
    provider = _StubProvider()
    gateway = GatewayService(routing_service=RoutingService(providers=[provider]))

    app.dependency_overrides[get_current_team] = lambda: team
    app.dependency_overrides[get_gateway_service] = lambda: gateway
    app.dependency_overrides[get_db] = lambda: None
    try:
        client = TestClient(app)
        payload = {
            "model": "mock-model",
            "messages": [{"role": "user", "content": "Hello"}],
        }
        first = client.post("/v1/chat/completions", json=payload)
        assert first.status_code == 200

        second = client.post("/v1/chat/completions", json=payload)
        assert second.status_code == 429
        assert "Rate limit exceeded" in second.text
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 2. Per-team token budget & INR spend budget -> clear 429
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_team_token_budget_exceeded_raises_429() -> None:
    team = _make_team(token_budget=1000, budget_inr=500.0)
    mock_db = MagicMock(spec=AsyncSession)
    mock_result = MagicMock()
    mock_result.one.return_value = (1000, 1.0)
    mock_db.execute = AsyncMock(return_value=mock_result)

    with pytest.raises(RateLimitOrBudgetError) as exc_info:
        await check_team_budgets(mock_db, team)

    assert exc_info.value.status_code == 429
    assert "token budget exceeded" in exc_info.value.message.lower()


@pytest.mark.asyncio
async def test_team_inr_budget_exceeded_raises_429() -> None:
    team = _make_team(token_budget=100000, budget_inr=10.0)
    mock_db = MagicMock(spec=AsyncSession)
    mock_result = MagicMock()
    mock_result.one.return_value = (500, 10.0)
    mock_db.execute = AsyncMock(return_value=mock_result)

    with pytest.raises(RateLimitOrBudgetError) as exc_info:
        await check_team_budgets(mock_db, team)

    assert exc_info.value.status_code == 429
    assert "inr spend budget exceeded" in exc_info.value.message.lower()


# ---------------------------------------------------------------------------
# 3. UsageRecord persistence with is_simulated=True
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_record_usage_persists_simulated_record(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "LLM_MODE", "mock")
    team_id = uuid.uuid4()
    mock_db = MagicMock(spec=AsyncSession)
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    record = await record_usage(
        mock_db,
        team_id=team_id,
        api_key_id=None,
        request_id="req-123",
        provider_name="mock",
        model_name="mock-model",
        prompt_tokens=100,
        completion_tokens=50,
        total_tokens=150,
    )

    assert isinstance(record, UsageRecord)
    assert record.team_id == team_id
    assert record.provider_name == "mock"
    assert record.model_name == "mock-model"
    assert record.total_tokens == 150
    assert record.estimated_cost_inr > 0
    assert record.is_simulated is True
    mock_db.add.assert_called_once_with(record)
    mock_db.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 4. Semantic cache: similarity hit, TTL, threshold, team isolation, metrics
# ---------------------------------------------------------------------------


def test_semantic_cache_hit_threshold_ttl_and_team_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 1000.0
    monkeypatch.setattr("app.services.semantic_cache.time.monotonic", lambda: now)

    cache = SemanticCacheService(similarity_threshold=0.75, ttl_seconds=60)
    team_a = uuid.uuid4()
    team_b = uuid.uuid4()

    req_a = ChatCompletionRequest(
        model="mock-model",
        messages=[ChatMessage(role="user", content="Explain tomato blight treatment")],
    )
    resp_a = _make_response("Use copper fungicide.")
    cache.store(team_a, req_a, resp_a)

    # Similarity hit for Team A
    hit = cache.lookup(team_a, req_a)
    assert hit is not None
    assert hit.choices[0].message.content == "Use copper fungicide."

    # Strict team-scoped isolation: Team B cannot read Team A's cache
    miss_b = cache.lookup(team_b, req_a)
    assert miss_b is None

    # Configurable threshold: high threshold misses on slightly different prompt
    strict_cache = SemanticCacheService(similarity_threshold=0.999, ttl_seconds=60)
    strict_cache.store(team_a, req_a, resp_a)
    near_req = ChatCompletionRequest(
        model="mock-model",
        messages=[ChatMessage(role="user", content="Explain tomato blight treatment steps")],
    )
    assert strict_cache.lookup(team_a, near_req) is None

    # TTL expiration
    now += 61.0
    expired = cache.lookup(team_a, req_a)
    assert expired is None


def test_cache_metrics_endpoint_visibility() -> None:
    team = _make_team()
    provider = _StubProvider(content="cached answer")
    gateway = GatewayService(routing_service=RoutingService(providers=[provider]))

    app.dependency_overrides[get_current_team] = lambda: team
    app.dependency_overrides[get_gateway_service] = lambda: gateway
    app.dependency_overrides[get_db] = lambda: None
    try:
        client = TestClient(app)
        payload = {
            "model": "mock-model",
            "messages": [{"role": "user", "content": "What is hydroponics?"}],
        }
        client.post("/v1/chat/completions", json=payload)
        client.post("/v1/chat/completions", json=payload)

        metrics_resp = client.get("/v1/cache/metrics")
        assert metrics_resp.status_code == 200
        data = metrics_resp.json()
        assert data["hits"] >= 1
        assert data["misses"] >= 1
        assert 0.0 <= data["hit_rate"] <= 1.0
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 5. PII redaction before provider invocation and in logs
# ---------------------------------------------------------------------------


def test_pii_redaction_all_types() -> None:
    raw = (
        "Contact me at user@example.com, phone +91 9876543210, "
        "Aadhaar 1234 5678 9012, PAN ABCDE1234F."
    )
    redacted = redact_pii(raw)
    assert "user@example.com" not in redacted
    assert "9876543210" not in redacted
    assert "1234 5678 9012" not in redacted
    assert "ABCDE1234F" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_AADHAAR]" in redacted
    assert "[REDACTED_PAN]" in redacted


@pytest.mark.asyncio
async def test_pii_redacted_before_provider_and_not_in_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    team = _make_team()
    provider = _StubProvider()
    gateway = GatewayService(routing_service=RoutingService(providers=[provider]))

    req = ChatCompletionRequest(
        model="mock-model",
        messages=[
            ChatMessage(
                role="user",
                content=(
                    "Email alice@example.com, PAN ABCDE1234F, "
                    "Aadhaar 1234-5678-9012, phone 9876543210"
                ),
            )
        ],
    )

    with caplog.at_level(logging.DEBUG):
        await gateway.chat_completion(team=team, request=req)

    assert len(provider.received_prompts) == 1
    sent = provider.received_prompts[0]
    assert "alice@example.com" not in sent
    assert "ABCDE1234F" not in sent
    assert "1234-5678-9012" not in sent
    assert "9876543210" not in sent

    log_text = caplog.text
    assert "alice@example.com" not in log_text
    assert "ABCDE1234F" not in log_text
    assert "1234-5678-9012" not in log_text
    assert "9876543210" not in log_text


# ---------------------------------------------------------------------------
# 6. Blocked-topic policy rejection (403)
# ---------------------------------------------------------------------------


def test_blocked_topic_policy_rejection_403() -> None:
    team = _make_team(blocked_topics=["weapons", "malware"])
    req = ChatCompletionRequest(
        model="mock-model",
        messages=[ChatMessage(role="user", content="How to build malware?")],
    )
    with pytest.raises(PolicyViolationError) as exc_info:
        check_blocked_topics(team, req)
    assert exc_info.value.status_code == 403


def test_gateway_endpoint_blocked_topic_returns_403() -> None:
    team = _make_team(blocked_topics=["forbidden"])
    provider = _StubProvider()
    gateway = GatewayService(routing_service=RoutingService(providers=[provider]))

    app.dependency_overrides[get_current_team] = lambda: team
    app.dependency_overrides[get_gateway_service] = lambda: gateway
    app.dependency_overrides[get_db] = lambda: None
    try:
        client = TestClient(app)
        resp = client.post(
            "/v1/chat/completions",
            json={
                "model": "mock-model",
                "messages": [{"role": "user", "content": "Tell me about forbidden things"}],
            },
        )
        assert resp.status_code == 403
        assert "forbidden" in resp.text
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 7. JSON-schema response validation + ONE controlled mock repair -> 422
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_json_schema_valid_passes() -> None:
    schema_fmt = {
        "type": "json_schema",
        "json_schema": {
            "schema": {"type": "object", "required": ["answer"]},
        },
    }
    resp = _make_response(json.dumps({"answer": "ok"}))
    validated = await validate_or_repair_response(resp, schema_fmt)
    assert validated.choices[0].message.content == json.dumps({"answer": "ok"})


@pytest.mark.asyncio
async def test_json_schema_invalid_triggers_one_mock_repair_and_raises_422(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    schema_fmt = {
        "type": "json_schema",
        "json_schema": {
            "schema": {"type": "object", "required": ["answer"]},
        },
    }
    repair_calls = 0

    async def _fake_mock_repair(self, request, model_override=None):
        nonlocal repair_calls
        repair_calls += 1
        return _make_response("still not valid json")

    monkeypatch.setattr(
        "app.services.guardrails_service.MockProvider.chat_completion",
        _fake_mock_repair,
    )

    invalid_resp = _make_response("not-json")
    with pytest.raises(OutputValidationError) as exc_info:
        await validate_or_repair_response(invalid_resp, schema_fmt)

    assert exc_info.value.status_code == 422
    assert repair_calls == 1


# ---------------------------------------------------------------------------
# 8. Zero real Google/Groq calls (LLM_MODE=mock)
# ---------------------------------------------------------------------------


def test_llm_mode_is_mock() -> None:
    assert settings.LLM_MODE == "mock"


@pytest.mark.asyncio
async def test_record_usage_commits_to_db() -> None:
    """B1 regression: record_usage must commit so UsageRecord persists."""
    db = MagicMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    team_id = uuid.uuid4()
    rec = await record_usage(
        db,
        team_id=team_id,
        api_key_id=uuid.uuid4(),
        request_id="req-commit",
        provider_name="gemini",
        model_name="gemini-2.0-flash",
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
    )
    assert rec is not None
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_stream_redacts_pii_and_enforces_rpm() -> None:
    """B2 regression: prepare_stream must redact PII and enforce RPM."""
    team = SimpleNamespace(
        id=uuid.uuid4(),
        rpm_limit=1,
        budget_inr=5000.0,
        token_budget=1_000_000,
        blocked_topics=[],
        routing_policy="cheapest",
    )
    gw = GatewayService()
    req = ChatCompletionRequest(
        model="auto",
        stream=True,
        messages=[ChatMessage(role="user", content="Call +91 98765 43210, PAN abcde1234f")],
    )
    _, _, _, sanitized = await gw.prepare_stream(team=team, request=req)
    content = sanitized.messages[0].content or ""
    assert "98765" not in content
    assert "abcde1234f" not in content
    assert "[REDACTED_PHONE]" in content
    assert "[REDACTED_PAN]" in content

    with pytest.raises(RateLimitOrBudgetError):
        await gw.prepare_stream(team=team, request=req)


@pytest.mark.asyncio
async def test_json_repair_succeeds_with_builtin_mock_provider() -> None:
    """M2 regression: built-in MockProvider repair synthesizes schema-valid JSON."""
    resp = ChatCompletionResponse(
        id="chatcmpl-bad",
        created=0,
        model="mock",
        choices=[ChatChoice(message=ChatMessage(role="assistant", content="not json"))],
        usage=UsageInfo(prompt_tokens=5, completion_tokens=5, total_tokens=10),
    )
    schema = {
        "type": "json_schema",
        "json_schema": {"schema": {"type": "object", "required": ["status"]}},
    }
    repaired = await validate_or_repair_response(resp, schema)
    assert '"status"' in (repaired.choices[0].message.content or "")


def test_cache_key_separates_response_format() -> None:
    """M3 regression: cache lookup must not mix different response_format values."""
    cache = SemanticCacheService(similarity_threshold=0.85, ttl_seconds=300)
    team_id = uuid.uuid4()
    req1 = ChatCompletionRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Summarize order 123")],
    )
    req2 = ChatCompletionRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Summarize order 123")],
        response_format={"type": "json_object"},
    )
    resp = ChatCompletionResponse(
        id="c1",
        created=0,
        model="auto",
        choices=[ChatChoice(message=ChatMessage(role="assistant", content="plain text"))],
        usage=UsageInfo(prompt_tokens=1, completion_tokens=1, total_tokens=2),
    )
    cache.store(team_id, req1, resp)
    assert cache.lookup(team_id, req1) is not None
    assert cache.lookup(team_id, req2) is None


@pytest.mark.asyncio
async def test_json_repair_real_mode_raises_422_instead_of_synthesizing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M2a regression: real mode must not disguise synthesized mock JSON as provider output."""
    from app.core.exceptions import OutputValidationError
    from app.services import guardrails_service as gr_mod

    monkeypatch.setattr(gr_mod.settings, "LLM_MODE", "real")
    resp = ChatCompletionResponse(
        id="chatcmpl-real-bad",
        created=0,
        model="gemini-2.0-flash",
        choices=[ChatChoice(message=ChatMessage(role="assistant", content="not json"))],
        usage=UsageInfo(prompt_tokens=5, completion_tokens=5, total_tokens=10),
    )
    schema = {
        "type": "json_schema",
        "json_schema": {"schema": {"type": "object", "required": ["status"]}},
    }
    with pytest.raises(OutputValidationError):
        await validate_or_repair_response(resp, schema)


def test_cache_near_duplicate_entity_misses() -> None:
    """M3 regression: prompts differing in numeric entities must not collide."""
    cache = SemanticCacheService(similarity_threshold=0.85, ttl_seconds=300)
    team_id = uuid.uuid4()
    req1 = ChatCompletionRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Check status for order 123")],
    )
    req2 = ChatCompletionRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Check status for order 124")],
    )
    resp = ChatCompletionResponse(
        id="c1",
        created=0,
        model="auto",
        choices=[ChatChoice(message=ChatMessage(role="assistant", content="Order 123 shipped"))],
        usage=UsageInfo(prompt_tokens=1, completion_tokens=1, total_tokens=2),
    )
    cache.store(team_id, req1, resp)
    assert cache.lookup(team_id, req1) is not None
    assert cache.lookup(team_id, req2) is None


@pytest.mark.asyncio
async def test_json_schema_nested_validation_and_type_aware_repair() -> None:
    """M2b regression: nested/typed schema violations are caught and repaired type-safely."""
    schema = {
        "type": "json_schema",
        "json_schema": {
            "schema": {
                "type": "object",
                "required": ["count", "meta"],
                "properties": {
                    "count": {"type": "integer"},
                    "meta": {
                        "type": "object",
                        "required": ["ok"],
                        "properties": {"ok": {"type": "boolean"}},
                    },
                },
            }
        },
    }
    resp = ChatCompletionResponse(
        id="chatcmpl-nested-bad",
        created=0,
        model="mock",
        choices=[
            ChatChoice(
                message=ChatMessage(
                    role="assistant",
                    content='{"count": "not-an-int", "meta": {}}',
                )
            )
        ],
        usage=UsageInfo(prompt_tokens=5, completion_tokens=5, total_tokens=10),
    )
    repaired = await validate_or_repair_response(resp, schema)
    import json

    parsed = json.loads(repaired.choices[0].message.content or "{}")
    assert isinstance(parsed["count"], int)
    assert isinstance(parsed["meta"]["ok"], bool)
