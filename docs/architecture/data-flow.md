# Data Flow

1. Client sends `POST /v1/chat/completions` with `Authorization: Bearer <key>`.
2. `get_current_team` hashes the key with SHA-256 and resolves the active `Team` from PostgreSQL.
3. `GatewayService` (shared via `app.state.gateway_service`) runs blocked-topic and chaos-header validation.
4. `RoutingService.select_candidates` orders providers using `PROVIDER_CATALOG` (`cheapest`, `fastest`, `best_quality`) or explicit model match.
5. In `mock` mode, `MockProvider` returns deterministic responses/SSE chunks with `retry_async` and `CircuitBreaker`.
6. In `real` mode, `reserve_real_provider_attempt` locks `real_provider_quota` (`id=1`), enforces `REAL_PROVIDER_CALL_LIMIT=3`, and records `RealProviderCall` before any outbound HTTP call; `complete_attempt` records the final outcome.


## Phase 3 Request Flow (Updated)

1. **API Gateway Layer**: `get_current_team` authenticates the Bearer API key (`Team` + `api_key_id`), then `GatewayService._preflight_governance` runs blocked-topic checks (`403`), PII redaction (messages + tool arguments), team token/INR budget checks (`429`), and per-key sliding-window RPM limits (`429`).
2. **Core AI Engine**: Non-streaming requests check the team-scoped `SemanticCacheService` (keyed by `team_id`, embedding, `model`, `temperature`, `tools`, `tool_choice`, `response_format`). Cache misses and streaming requests proceed to `RoutingService` + `CircuitBreaker` + `RealProviderCall` quota gate.
3. **Output & Ledger**: Non-streaming responses pass through `validate_or_repair_response` (up to 1 `MockProvider` repair attempt, `422` if still invalid), commit `UsageRecord` to PostgreSQL, and populate the semantic cache. Streaming requests commit `UsageRecord` upon stream completion.

See [tomato-ai-gateway-architecture.drawio](tomato-ai-gateway-architecture.drawio) for the editable diagram.
