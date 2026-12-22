# Data Flow

1. Client sends `POST /v1/chat/completions` with `Authorization: Bearer <key>`.
2. `get_current_team` hashes the key with SHA-256 and resolves the active `Team` from PostgreSQL.
3. `GatewayService` (shared via `app.state.gateway_service`) runs blocked-topic and chaos-header validation.
4. `RoutingService.select_candidates` orders providers using `PROVIDER_CATALOG` (`cheapest`, `fastest`, `best_quality`) or explicit model match.
5. In `mock` mode, `MockProvider` returns deterministic responses/SSE chunks with `retry_async` and `CircuitBreaker`.
6. In `real` mode, `reserve_real_provider_attempt` locks `real_provider_quota` (`id=1`), enforces `REAL_PROVIDER_CALL_LIMIT=3`, and records `RealProviderCall` before any outbound HTTP call; `complete_attempt` records the final outcome.
