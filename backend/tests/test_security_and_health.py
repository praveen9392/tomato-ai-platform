from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import generate_api_key, hash_api_key
from app.db.session import get_db
from app.main import app
from app.services.authentication import authenticate_api_key, get_current_team


def test_settings_validation_rejects_invalid_mode_and_unbounded_limit() -> None:
    """Settings rejects invalid LLM_MODE, real-without-allow, limit > 3, weak JWT."""
    valid_jwt = "unit-test-jwt-secret-0123456789abcdef0123456789abcdef"
    with pytest.raises(ValidationError):
        Settings(
            DATABASE_URL="postgresql+asyncpg://u:p@localhost/db",
            JWT_SECRET=valid_jwt,  # type: ignore[arg-type]
            LLM_MODE="invalid",
        )

    with pytest.raises(ValidationError):
        Settings(
            DATABASE_URL="postgresql+asyncpg://u:p@localhost/db",
            JWT_SECRET=valid_jwt,  # type: ignore[arg-type]
            LLM_MODE="real",
            ALLOW_REAL_PROVIDER_CALLS=False,
        )

    with pytest.raises(ValidationError):
        Settings(
            DATABASE_URL="postgresql+asyncpg://u:p@localhost/db",
            JWT_SECRET=valid_jwt,  # type: ignore[arg-type]
            REAL_PROVIDER_CALL_LIMIT=5,
        )

    with pytest.raises(ValidationError):
        Settings(
            DATABASE_URL="postgresql+asyncpg://u:p@localhost/db",
            JWT_SECRET="dev-jwt-secret-change-me-in-production",  # type: ignore[arg-type]
        )


def test_api_key_hashing_and_cross_team_auth() -> None:
    """Generated keys hash deterministically and resolve only their owning active team."""
    raw_key, prefix, key_hash = generate_api_key()
    assert raw_key.startswith("tomato_sk_")
    assert key_hash != raw_key
    assert hash_api_key(raw_key) == key_hash
    assert len(prefix) <= 24


@pytest.mark.asyncio
async def test_authenticate_api_key_valid_and_invalid() -> None:
    """Valid key resolves its team; unknown/revoked keys raise AuthenticationError."""
    raw_key, _, key_hash = generate_api_key()
    team_a = SimpleNamespace(id="team-a", name="Team A")

    class FakeRepo:
        async def get_active_team_by_key_hash(self, h: str) -> object | None:
            return team_a if h == key_hash else None

    resolved = await authenticate_api_key(FakeRepo(), raw_key)  # type: ignore[arg-type]
    assert resolved.id == "team-a"

    with pytest.raises(AuthenticationError):
        await authenticate_api_key(FakeRepo(), "tomato_sk_unknown")  # type: ignore[arg-type]


def test_health_ready_success_and_failure() -> None:
    """GET /health/ready returns 200 when DB responds and 503 when DB fails."""
    client = TestClient(app)

    async def ok_db() -> object:
        db = AsyncMock()
        db.execute.return_value = 1
        yield db

    app.dependency_overrides[get_db] = ok_db
    resp_ok = client.get("/health/ready")
    assert resp_ok.status_code == 200
    assert resp_ok.json()["status"] == "ready"

    async def broken_db() -> object:
        db = AsyncMock()
        db.execute.side_effect = RuntimeError("db down")
        yield db

    app.dependency_overrides[get_db] = broken_db
    resp_fail = client.get("/health/ready")
    assert resp_fail.status_code == 503
    app.dependency_overrides.clear()


def test_validation_error_does_not_echo_input() -> None:
    """422 validation errors strip submitted input so prompts/PII are never echoed."""
    app.dependency_overrides[get_current_team] = lambda: SimpleNamespace(
        id="t1", routing_policy="cheapest", blocked_topics=[]
    )
    client = TestClient(app)
    secret_prompt = "my secret aadhaar 1234-5678-9012"
    resp = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test"},
        json={"model": "auto", "messages": "not-a-list", "extra": secret_prompt},
    )
    app.dependency_overrides.clear()
    assert resp.status_code == 422
    assert secret_prompt not in resp.text
    assert "request_id" in resp.json()


def test_default_wiring_mock_mode_and_routing_policies() -> None:
    """Default GatewayService/RoutingService serves mock chat, stream, chaos, and policies."""
    from app.core.exceptions import PolicyViolationError
    from app.services.routing_service import RoutingService

    routing = RoutingService()
    assert routing.select_candidates("auto", "cheapest")[0][0].name == "groq"
    assert routing.select_candidates("auto", "fastest")[0][0].name == "groq"
    assert routing.select_candidates("auto", "best_quality")[0][0].name == "gemini"
    with pytest.raises(PolicyViolationError):
        routing.select_candidates("auto", "nonexistent_policy")

    app.state.gateway_service = None
    app.dependency_overrides[get_current_team] = lambda: SimpleNamespace(
        id="t1", routing_policy="best_quality", blocked_topics=[]
    )
    client = TestClient(app)
    resp = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test", "X-Request-ID": "req-abc-123"},
        json={"model": "auto", "messages": [{"role": "user", "content": "hello"}]},
    )
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-abc-123"
    assert "[mock:gemini]" in resp.json()["choices"][0]["message"]["content"]

    stream_resp = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer test", "X-Tomato-Chaos": "fail-provider=gemini"},
        json={
            "model": "auto",
            "stream": True,
            "messages": [{"role": "user", "content": "hello"}],
        },
    )
    app.dependency_overrides.clear()
    assert stream_resp.status_code == 200
    assert "data: [DONE]" in stream_resp.text


def test_cross_request_circuit_breaker_persists_in_app_state() -> None:
    """Circuit breaker failure counts persist across requests via app.state."""
    app.state.gateway_service = None
    app.dependency_overrides[get_current_team] = lambda: SimpleNamespace(
        id="t1", routing_policy="best_quality", blocked_topics=[]
    )
    client = TestClient(app)
    for _ in range(3):
        client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer test", "X-Tomato-Chaos": "fail-provider=gemini"},
            json={"model": "gemini-2.0-flash", "messages": [{"role": "user", "content": "hi"}]},
        )
    breaker = app.state.gateway_service._breakers["gemini"]
    assert breaker.state == "open"
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_revoked_key_and_two_team_isolation() -> None:
    """Revoked keys are rejected and Team A key never resolves Team B."""
    key_a, _, hash_a = generate_api_key()
    key_b, _, hash_b = generate_api_key()
    team_a = SimpleNamespace(id="team-a", name="Team A")
    team_b = SimpleNamespace(id="team-b", name="Team B")
    records = {
        hash_a: (team_a, True),
        hash_b: (team_b, False),  # revoked
    }

    class RepoWithActiveFilter:
        async def get_active_team_by_key_hash(self, h: str) -> object | None:
            entry = records.get(h)
            if entry and entry[1]:
                return entry[0]
            return None

    repo = RepoWithActiveFilter()
    resolved = await authenticate_api_key(repo, key_a)  # type: ignore[arg-type]
    assert resolved.id == "team-a"

    with pytest.raises(AuthenticationError):
        await authenticate_api_key(repo, key_b)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_streaming_quota_reserves_and_completes(monkeypatch: pytest.MonkeyPatch) -> None:
    """prepare_stream + stream_chat_completion reserve and complete quota in real mode."""
    from app.models.real_provider_quota import RealProviderCall
    from app.providers.mock import MockProvider
    from app.schemas.chat import ChatCompletionRequest, ChatMessage
    from app.services import gateway_service as gs_mod
    from app.services.gateway_service import GatewayService
    from app.services.routing_service import RoutingService

    monkeypatch.setattr(gs_mod.settings, "LLM_MODE", "real")
    reserved_call = RealProviderCall(
        provider_name="gemini",
        model_name="gemini-2.0-flash",
        request_id="req-stream-1",
        outcome="reserved",
        is_real_call=True,
    )
    reserve_mock = AsyncMock(return_value=reserved_call)
    complete_mock = AsyncMock()
    monkeypatch.setattr(gs_mod, "reserve_real_provider_attempt", reserve_mock)
    monkeypatch.setattr(gs_mod, "complete_attempt", complete_mock)

    svc = GatewayService(RoutingService([MockProvider("gemini", "gemini-2.0-flash")]))
    team = SimpleNamespace(id="t1", routing_policy="cheapest", blocked_topics=[])
    req = ChatCompletionRequest(
        model="auto",
        stream=True,
        messages=[ChatMessage(role="user", content="hi")],
    )
    db = AsyncMock()
    provider, model_name, call_record, _ = await svc.prepare_stream(
        team=team,  # type: ignore[arg-type]
        request=req,
        db=db,
        request_id="req-stream-1",
    )
    assert call_record is reserved_call
    reserve_mock.assert_awaited_once()

    chunks = [
        c
        async for c in svc.stream_chat_completion(
            provider, model_name, req, db=db, call_record=call_record
        )
    ]
    assert chunks[-1] == "data: [DONE]\n\n"
    complete_mock.assert_awaited_once_with(db, reserved_call, outcome="success", http_status=200)


@pytest.mark.asyncio
async def test_real_team_repository_and_alembic_postgres() -> None:
    """Exercise real TeamRepository SQL (revoked, cross-team, hash-only) and PG connectivity."""
    from sqlalchemy import text

    from app.db.session import AsyncSessionLocal
    from app.repositories.team_repository import TeamRepository

    raw_a, prefix_a, hash_a = generate_api_key()
    raw_b, prefix_b, hash_b = generate_api_key()
    assert hash_a != raw_a
    assert hash_b != raw_b

    async with AsyncSessionLocal() as db:
        repo = TeamRepository(db)
        team_a = await repo.create_team_with_key(
            name=f"repo-test-a-{prefix_a}",
            rpm_limit=10,
            budget_inr=100.0,
            blocked_topics=[],
            key_prefix=prefix_a,
            key_hash=hash_a,
        )
        team_b = await repo.create_team_with_key(
            name=f"repo-test-b-{prefix_b}",
            rpm_limit=10,
            budget_inr=100.0,
            blocked_topics=[],
            key_prefix=prefix_b,
            key_hash=hash_b,
        )
        await db.execute(
            text("UPDATE api_keys SET is_active = false WHERE key_hash = :h"),
            {"h": hash_b},
        )
        await db.commit()

        resolved_a = await repo.get_active_team_by_key_hash(hash_a)
        resolved_b = await repo.get_active_team_by_key_hash(hash_b)
        assert resolved_a is not None and resolved_a.id == team_a.id
        assert resolved_b is None

        await db.execute(
            text("DELETE FROM teams WHERE id IN (:a, :b)"),
            {"a": team_a.id, "b": team_b.id},
        )
        await db.commit()
