# Tomato AI Platform — Architecture

## System Overview
```
Client App / UI (React + Vite + Three.js)
        │  Authorization: Bearer <API_KEY> | <JWT>
        ▼
FastAPI Gateway (backend/app/main.py)
  ├── Auth & Team Isolation (authentication.py, team_repository.py)
  ├── Governance & Guardrails (governance_service.py, guardrails_service.py)
  ├── Semantic Cache (semantic_cache.py — tenant-isolated)
  ├── Policy Router & Resilience (routing_service.py, resilience.py)
  └── Provider Adapters (providers/{mock,gemini,groq}.py)
        │
        ├──► PostgreSQL (teams, api_keys, users, prompt_*, eval_*, trace_events, mock_orders, refund_requests, real_provider_quota)
        └──► Async Observability Worker (asyncio.Queue -> trace_events)
```

## Key Design Decisions & Trade-offs
- **Provider Isolation**: All upstream HTTP calls live exclusively inside `backend/app/providers/`.
- **Async Observability**: Gateway responses never block on trace persistence; events are redacted and enqueued via `put_nowait` to a background worker started in FastAPI `lifespan`.
- **Composite Multi-Tenant Keys**: `mock_orders` uses `(order_id, team_id)` as a composite primary key to prevent cross-team collisions.
- **Quota Safety**: Real-provider calls are gated by `SELECT ... FOR UPDATE` on `real_provider_quota` before any upstream request is attempted.
