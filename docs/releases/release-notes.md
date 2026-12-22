# Release Notes

## Current (`feat/phase-2-providers-routing`)
- Implemented `MockProvider`, `GeminiProvider` (header auth, `GOOGLE_API_KEY` alias), and `GroqProvider`.
- Added data-backed `RoutingService` (`PROVIDER_CATALOG`), app-scoped `CircuitBreaker`, `retry_async`, and PostgreSQL global quota enforcement (`reserve_real_provider_attempt` / `complete_attempt`) for both non-streaming and streaming paths.
- Added `LookupType` / `LookupValue` models and Alembic migrations.
- 20/20 automated tests passing in mock mode.
