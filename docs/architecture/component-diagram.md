# Component Diagram

```mermaid
flowchart LR
    Client["Client / Agent"] --> GW["FastAPI Gateway (/v1/chat/completions)"]
    GW --> Auth["Bearer Auth (TeamRepository)"]
    GW --> GS["GatewayService (app.state)"]
    GS --> RS["RoutingService (PROVIDER_CATALOG)"]
    GS --> CB["CircuitBreaker + retry_async"]
    GS --> QS["quota_service (SELECT FOR UPDATE)"]
    RS --> Mock["MockProvider (default)"]
    RS --> Gemini["GeminiProvider (real mode)"]
    RS --> Groq["GroqProvider (real mode)"]
    QS --> PG[("PostgreSQL")]
```
