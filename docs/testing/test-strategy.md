# Test Strategy

All automated tests run in `mock` mode (**0 real provider calls**):
- `test_health.py`: Liveness and root endpoints.
- `test_gateway.py`: Missing-key 401, eval hooks, chaos fallback, streaming, tool calls.
- `test_providers_resilience.py`: `MockProvider`, `CircuitBreaker`, `retry_async`, `GroqProvider` mock gate, global quota cap.
- `test_security_and_health.py`: Settings validation, API-key hashing, revoked-key isolation, `/health/ready`, 422 non-echo, default-wiring, cross-request breaker, streaming quota.
