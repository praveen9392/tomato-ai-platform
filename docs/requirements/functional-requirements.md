# Functional Requirements

1. **OpenAI-Compatible Gateway**: `POST /v1/chat/completions` supporting non-streaming and SSE streaming responses, plus tool/function calling.
2. **Team Authentication & Isolation**: Bearer API-key authentication (`tomato_sk_...`) with hash-only storage and team-scoped policy enforcement.
3. **Mock-First Execution**: `LLM_MODE=mock` by default using `MockProvider` (`gemini`, `groq`), with 0 external calls.
4. **Routing Policies**: `model: "auto"` routes via `cheapest`, `fastest`, or `best_quality` using `PROVIDER_CATALOG` metrics, plus explicit model selection.
5. **Resilience & Chaos**: App-scoped `CircuitBreaker`, `retry_async` (0 retries in `real` mode), and `X-Tomato-Chaos: fail-provider=<name>`.
6. **Global Real-Call Quota**: Hard cap of 3 real-provider attempts enforced via PostgreSQL `SELECT ... FOR UPDATE`.
