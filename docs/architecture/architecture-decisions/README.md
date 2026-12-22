# Architecture Decisions

- **ADR-001 Mock-First Default**: `LLM_MODE=mock` is the default; real adapters require both `LLM_MODE=real` and `ALLOW_REAL_PROVIDER_CALLS=true`.
- **ADR-002 Secrets in `.env` Only**: Provider keys use `SecretStr` in `Settings`; team API keys are stored as SHA-256 hashes only.
- **ADR-003 App-Scoped Circuit Breakers**: `GatewayService` is stored on `app.state` so breaker state persists across requests.
