# Release Notes

## Current (`feat/phase-2-providers-routing`)
- Implemented `MockProvider`, `GeminiProvider` (header auth, `GOOGLE_API_KEY` alias), and `GroqProvider`.
- Added data-backed `RoutingService` (`PROVIDER_CATALOG`), app-scoped `CircuitBreaker`, `retry_async`, and PostgreSQL global quota enforcement (`reserve_real_provider_attempt` / `complete_attempt`) for both non-streaming and streaming paths.
- Added `LookupType` / `LookupValue` models and Alembic migrations.
- 20/20 automated tests passing in mock mode.


## Phase 3 — Budgets, Rate Limits, Semantic Cache, and Guardrails (2026-12-23)
- Added per-team token & INR spend budgets (`Team.token_budget`, `Team.budget_inr`) and per-key sliding-window RPM rate limiting (`429` responses) with committed `UsageRecord` persistence.
- Added team-scoped semantic cache (`SemanticCacheService`) with configurable threshold/TTL, parameter-aware cache keys, and `GET /v1/cache/metrics`.
- Added PII redaction (phone, email, Aadhaar, PAN, tool arguments), blocked-topic policy checks (`403`), and JSON-schema validation with single mock repair (`422` on failure) across both non-streaming and streaming paths.
