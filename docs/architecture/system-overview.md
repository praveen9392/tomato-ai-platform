# System Overview

**Tomato AI Platform** is a multi-tenant Enterprise LLM Gateway that decouples client applications from upstream LLM providers (Groq, Gemini, Mock) while enforcing governance, caching, guardrails, prompt lifecycle management, and observability.

## Component Responsibility & Latency Budget

| Layer | Module(s) | Responsibility | Hot-Path Budget | Failure Behavior |
|---|---|---|---|---|
| **Edge / Middleware** | `app/main.py` | Correlation `X-Request-ID`, structured JSON logging, centralized exception sanitization, CORS | `< 1 ms` | Sanitizes 422/500 bodies; never leaks prompts or secrets |
| **Authentication** | `services/authentication.py`, `api/auth.py` | Bearer API key hash lookup (`team_repository.py`) + JWT user auth (`/v1/auth/*`) | `~2 ms` (DB) | `401` on missing, invalid, revoked, or expired credentials |
| **Governance & Guardrails** | `services/governance_service.py`, `services/guardrails_service.py` | Per-team RPM, token/INR budget checks, blocked-topic `403`, PII redaction, JSON-schema repair | `< 2 ms` | `429` on RPM/budget; `403` on blocked topics; `422` on invalid schema |
| **Semantic Cache** | `services/semantic_cache.py` | Tenant-isolated cosine + numeric-guard lookup | `< 1 ms` | Cache miss falls through cleanly to Policy Router |
| **Policy Router & Resilience** | `services/routing_service.py`, `services/resilience.py` | `cheapest` / `fastest` / `best_quality` selection, circuit breaker, chaos injection | `< 1 ms` | Opens circuit on repeated failures; falls back in mock mode |
| **Observability** | `services/observability_service.py` | Non-blocking `put_nowait` trace emission + background Postgres persistence | `0 ms` (async) | Drops with warning if queue (1000) is full; never blocks chat |
