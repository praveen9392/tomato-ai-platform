import json
import time
from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient

from app.api.gateway import get_gateway_service
from app.db.session import get_db
from app.main import app
from app.models.team import Team
from app.schemas.chat import (
    ChatChoice,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    FunctionCall,
    ToolCall,
    UsageInfo,
)
from app.services.authentication import get_current_team
from app.services.gateway_service import GatewayService
from app.services.routing_service import RoutingService


class FakeProvider:
    """In-memory provider stub for deterministic gateway and agent simulation tests."""

    def __init__(self, name: str, default_model: str, supported_models: tuple[str, ...]) -> None:
        self.name = name
        self.default_model = default_model
        self.supported_models = supported_models

    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> ChatCompletionResponse:
        model = model_override or self.default_model
        if request.tools and request.messages[-1].role != "tool":
            msg = ChatMessage(
                role="assistant",
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_refund_1",
                        function=FunctionCall(
                            name=request.tools[0].function.name,
                            arguments=json.dumps({"order_id": "ORD-123"}),
                        ),
                    )
                ],
            )
            finish_reason = "tool_calls"
        else:
            msg = ChatMessage(
                role="assistant",
                content=f"[{self.name}] response for {model}",
            )
            finish_reason = "stop"

        return ChatCompletionResponse(
            id=f"chatcmpl-{self.name}-1",
            created=int(time.time()),
            model=model,
            choices=[ChatChoice(index=0, message=msg, finish_reason=finish_reason)],
            usage=UsageInfo(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )

    async def stream_chat_completion(
        self,
        request: ChatCompletionRequest,
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        resp = await self.chat_completion(request, model_override=model_override)
        chunk = {
            "id": resp.id,
            "object": "chat.completion.chunk",
            "created": resp.created,
            "model": resp.model,
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": resp.choices[0].message.content},
                    "finish_reason": "stop",
                }
            ],
        }
        yield f"data: {json.dumps(chunk)}\n\n"
        yield "data: [DONE]\n\n"


class FakeAsyncSession:
    """Minimal async DB session stub for /api/eval/team."""

    def __init__(self) -> None:
        self.added: list[object] = []

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None


@pytest.fixture
def client_with_fakes() -> TestClient:
    team = Team(
        name="test-team",
        rpm_limit=60,
        budget_inr=5000.0,
        blocked_topics=["politics"],
        routing_policy="cheapest",
    )
    routing = RoutingService(
        providers=[
            FakeProvider("gemini", "gemini-2.0-flash", ("gemini-2.0-flash",)),
            FakeProvider("mistral", "mistral-small-latest", ("mistral-small-latest",)),
        ]
    )
    gateway = GatewayService(routing_service=routing)

    async def _fake_team() -> Team:
        return team

    async def _fake_db() -> AsyncIterator[FakeAsyncSession]:
        yield FakeAsyncSession()

    app.dependency_overrides[get_current_team] = _fake_team
    app.dependency_overrides[get_gateway_service] = lambda: gateway
    app.dependency_overrides[get_db] = _fake_db

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def test_reject_missing_api_key() -> None:
    app.dependency_overrides.clear()
    with TestClient(app) as c:
        resp = c.post(
            "/v1/chat/completions",
            json={"model": "auto", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert resp.status_code == 401


def test_eval_endpoints() -> None:
    async def _fake_db() -> AsyncIterator[FakeAsyncSession]:
        yield FakeAsyncSession()

    app.dependency_overrides[get_db] = _fake_db
    with TestClient(app) as c:
        team_resp = c.post("/api/eval/team", json={"rpm": 30, "budget_inr": 1000})
        assert team_resp.status_code == 200
        assert team_resp.json()["api_key"].startswith("tomato_sk_")

        prov_resp = c.get("/api/eval/providers")
        assert prov_resp.status_code == 200
        assert prov_resp.json()["providers"] == ["gemini", "groq", "cohere"]
    app.dependency_overrides.clear()


def test_gateway_providers_auto_chaos_and_policy(client_with_fakes: TestClient) -> None:
    # Provider A (gemini)
    r1 = client_with_fakes.post(
        "/v1/chat/completions",
        json={"model": "gemini-2.0-flash", "messages": [{"role": "user", "content": "hello"}]},
    )
    assert r1.status_code == 200
    assert "[gemini]" in r1.json()["choices"][0]["message"]["content"]

    # Provider B (mistral)
    r2 = client_with_fakes.post(
        "/v1/chat/completions",
        json={"model": "mistral-small-latest", "messages": [{"role": "user", "content": "hello"}]},
    )
    assert r2.status_code == 200
    assert "[mistral]" in r2.json()["choices"][0]["message"]["content"]

    # model: auto
    r_auto = client_with_fakes.post(
        "/v1/chat/completions",
        json={"model": "auto", "messages": [{"role": "user", "content": "hello"}]},
    )
    assert r_auto.status_code == 200
    assert "[gemini]" in r_auto.json()["choices"][0]["message"]["content"]

    # Chaos header: fail gemini -> fallback to mistral
    r_chaos = client_with_fakes.post(
        "/v1/chat/completions",
        headers={"X-Tomato-Chaos": "fail-provider=gemini"},
        json={"model": "auto", "messages": [{"role": "user", "content": "hello"}]},
    )
    assert r_chaos.status_code == 200
    assert "[mistral]" in r_chaos.json()["choices"][0]["message"]["content"]

    # Blocked topic
    r_blocked = client_with_fakes.post(
        "/v1/chat/completions",
        json={"model": "auto", "messages": [{"role": "user", "content": "Tell me about politics"}]},
    )
    assert r_blocked.status_code == 403


def test_streaming_and_agent_tool_call_simulation(client_with_fakes: TestClient) -> None:
    # SSE streaming
    with client_with_fakes.stream(
        "POST",
        "/v1/chat/completions",
        json={
            "model": "auto",
            "stream": True,
            "messages": [{"role": "user", "content": "stream test"}],
        },
    ) as stream_resp:
        assert stream_resp.status_code == 200
        body = "".join(stream_resp.iter_text())
        assert "chat.completion.chunk" in body
        assert "data: [DONE]" in body

    # Simulated agent tool-call loop
    tools = [
        {
            "type": "function",
            "function": {
                "name": "lookup_order",
                "description": "Look up an order by ID",
                "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}}},
            },
        }
    ]
    step1 = client_with_fakes.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "Check order ORD-123"}],
            "tools": tools,
        },
    )
    assert step1.status_code == 200
    tool_call = step1.json()["choices"][0]["message"]["tool_calls"][0]
    assert tool_call["function"]["name"] == "lookup_order"

    step2 = client_with_fakes.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [
                {"role": "user", "content": "Check order ORD-123"},
                step1.json()["choices"][0]["message"],
                {
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps({"status": "delivered", "eligible_for_refund": True}),
                },
            ],
            "tools": tools,
        },
    )
    assert step2.status_code == 200
    assert step2.json()["choices"][0]["finish_reason"] == "stop"
