import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_api_key
from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.main import app
from app.models.api_key import APIKey
from app.models.refund import MockOrder
from app.models.team import Team
from app.services import observability_service, refund_tools


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        yield session
    await engine.dispose()


@pytest_asyncio.fixture
async def auth_headers(db_session: AsyncSession) -> dict[str, str]:
    team = Team(
        id=uuid.uuid4(),
        name="Phase4 Team",
    )
    db_session.add(team)
    raw_key = "tomato-phase4-test-key"
    api_key = APIKey(
        team_id=team.id,
        key_hash=hash_api_key(raw_key),
        key_prefix=raw_key[:12],
        is_active=True,
    )
    db_session.add(api_key)
    await db_session.commit()
    return {"Authorization": f"Bearer {raw_key}"}


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_prompt_registry_versioning_and_promotion(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    # Create v1
    r1 = await client.post(
        "/v1/prompts",
        headers=auth_headers,
        json={
            "name": "refund-summary",
            "content": "Summarize refund for {{input}}",
            "variables": ["input"],
            "metadata": {"author": "alice"},
            "created_by": "alice",
        },
    )
    assert r1.status_code == 201
    assert r1.json()["version"] == 1
    assert r1.json()["is_active"] is False

    # Promote v1
    p1 = await client.post(
        "/v1/prompts/refund-summary/versions/1/promote",
        headers=auth_headers,
        json={"promoted_by": "alice"},
    )
    assert p1.status_code == 200
    assert p1.json()["is_active"] is True
    assert p1.json()["promoted_by"] == "team:Phase4 Team"
    assert p1.json()["promoted_at"] is not None

    # Create v2 without changing active v1
    r2 = await client.post(
        "/v1/prompts",
        headers=auth_headers,
        json={
            "name": "refund-summary",
            "content": "Detailed summary for {{input}}",
            "variables": ["input"],
            "created_by": "bob",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["version"] == 2
    assert r2.json()["is_active"] is False

    # Active version is still 1
    listed = await client.get("/v1/prompts", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["active_version"] == 1


@pytest.mark.asyncio
async def test_eval_runner_comparison_and_refuses_real_mode(
    client: AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Create two prompt versions
    await client.post(
        "/v1/prompts",
        headers=auth_headers,
        json={"name": "qa-prompt", "content": "Answer: {{input}}"},
    )
    await client.post(
        "/v1/prompts",
        headers=auth_headers,
        json={"name": "qa-prompt", "content": "Please answer carefully: {{input}}"},
    )

    # Create dataset
    ds_resp = await client.post(
        "/v1/evals/datasets",
        headers=auth_headers,
        json={
            "name": "smoke-ds",
            "items": [
                {"input": "hello", "expected": "mock"},
                {"input": "refund", "expected": "mock"},
            ],
        },
    )
    assert ds_resp.status_code == 201
    dataset_id = ds_resp.json()["id"]

    # Run comparison in mock mode
    run_resp = await client.post(
        "/v1/evals/runs",
        headers=auth_headers,
        json={
            "dataset_id": dataset_id,
            "prompt_name": "qa-prompt",
            "version_a": 1,
            "version_b": 2,
            "model_a": "mock-fast",
            "model_b": "mock-strong",
        },
    )
    assert run_resp.status_code == 201
    results = run_resp.json()["results"]
    assert results["mode"] == "mock"
    assert "accuracy" in results["config_a"]
    assert "avg_latency_ms" in results["config_a"]
    assert "estimated_cost_inr" in results["config_a"]

    # Refuse real mode
    monkeypatch.setattr(settings, "LLM_MODE", "real")
    refused = await client.post(
        "/v1/evals/runs",
        headers=auth_headers,
        json={
            "dataset_id": dataset_id,
            "prompt_name": "qa-prompt",
            "version_a": 1,
            "version_b": 2,
        },
    )
    assert refused.status_code == 422


@pytest.mark.asyncio
async def test_observability_redaction_and_metrics(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    while not observability_service._trace_queue.empty():
        observability_service._trace_queue.get_nowait()
        observability_service._trace_queue.task_done()
    redacted = observability_service.redact_sensitive_text(
        "Contact user@example.com or +91 9876543210 with key sk-1234567890abcdef"
    )
    assert redacted is not None
    assert "user@example.com" not in redacted
    assert "9876543210" not in redacted
    assert "sk-1234567890abcdef" not in redacted

    # Call gateway to emit a trace
    chat_resp = await client.post(
        "/v1/chat/completions",
        headers=auth_headers,
        json={"model": "mock-fast", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert chat_resp.status_code == 200

    await observability_service.flush_traces()

    metrics_resp = await client.get("/v1/observability/metrics", headers=auth_headers)
    assert metrics_resp.status_code == 200
    data = metrics_resp.json()
    assert data["total_requests"] >= 1
    assert "p50_latency_ms" in data
    assert "p95_latency_ms" in data
    assert "real_calls_used" in data
    assert "real_calls_remaining" in data


def test_refund_tools_deterministic() -> None:
    perishable_order = MockOrder(
        order_id="ORD-1",
        team_id="team-1",
        customer_name="Ravi",
        item_name="Fresh Tomatoes",
        amount_inr=250.0,
        status="delivered",
        days_since_delivery=1,
        is_perishable=True,
    )
    res = refund_tools.check_refund_eligibility(perishable_order, "spoiled")
    assert res["eligible"] is True
    assert res["refund_amount_inr"] == 250.0

    expired_order = MockOrder(
        order_id="ORD-2",
        team_id="team-1",
        customer_name="Ravi",
        item_name="Fresh Tomatoes",
        amount_inr=250.0,
        status="delivered",
        days_since_delivery=5,
        is_perishable=True,
    )
    res_exp = refund_tools.check_refund_eligibility(expired_order, "spoiled")
    assert res_exp["eligible"] is False
    assert res_exp["reason_code"] == "window_expired"


@pytest.mark.asyncio
async def test_refund_agent_endpoint(
    client: AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    # Seed a mock order for the authenticated team
    me_resp = await client.get("/v1/observability/metrics", headers=auth_headers)
    assert me_resp.status_code == 200

    # Resolve team_id from auth_headers by creating a prompt or checking team
    # In conftest, test_team has id 'team-test' or similar; let's query MockOrder after inserting
    from sqlalchemy import select

    from app.models.team import Team

    team = (await db_session.execute(select(Team).limit(1))).scalar_one()
    order = MockOrder(
        order_id="ORD-100",
        team_id=team.id,
        customer_name="Asha",
        item_name="Organic Tomatoes",
        amount_inr=180.0,
        status="delivered",
        days_since_delivery=1,
        is_perishable=True,
    )
    db_session.add(order)
    await db_session.commit()

    resp = await client.post(
        "/v1/agents/refund/resolve",
        headers=auth_headers,
        json={"order_id": "ORD-100", "reason": "spoiled"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["order_id"] == "ORD-100"
    assert body["status"] == "approved"
    assert body["refund_amount_inr"] == 180.0
    assert body["gateway_provider"] in {"mock", "groq", "gemini"}
