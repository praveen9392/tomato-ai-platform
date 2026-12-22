
# Tomato AI Platform: The LLM Gateway 40 Teams Ship On

**Role:** AI Engineer  
**Company:** Scale  
**Project:** Tomato AI Platform

---

## 1. Overview

Tomato has 40 product teams calling 5 LLM providers directly.

The bill is unpredictable. One provider outage took customer support down for 3 hours. Nobody knows which prompt version is live, and customer phone numbers leak into logs.

Build Tomato's internal AI platform: an OpenAI-compatible gateway with routing, fallbacks, caching, guardrails, budgets, a prompt registry, evals and tracing.

Then prove it by running a real agent on it.

---

## 2. Expected Architecture (Multiple Services)

### 2.1 Gateway (Data Plane)
- OpenAI-compatible API.
- Streaming support.
- Tool calling support.
- Runs on the hot path.

### 2.2 Control Plane + Admin UI
- Team management.
- API key management.
- Budget management.
- Routing policies.
- Prompt registry.

### 2.3 Async Trace Pipeline
- Gateway → Queue → Trace Store.
- Trace processing must never block a request.

### 2.4 Evaluation Runner
- Background jobs.
- Compare prompt versions.
- Compare different LLM models.

### 2.5 Reference Application
- Tomato refund-resolution agent.
- Must communicate with LLMs exclusively through the gateway.

---

## 3. Suggested Technology Stack

Any technology stack is acceptable.

Suggested technologies:

| Component | Suggested Technologies |
|---|---|
| Gateway | Go, Node.js or Python |
| Control Plane | Python / Node.js |
| Database | PostgreSQL |
| Rate Limiting & Cache | Redis |
| Semantic Cache | pgvector / Qdrant |
| Trace Storage | ClickHouse / PostgreSQL / OpenSearch |
| Queue | Redis Streams / Kafka / SQS |

**Mandatory:** At least 2 real LLM providers.

---

## 4. Required API Contract

### 4.1 Chat Completions API

**Endpoint:**

`POST /v1/chat/completions`

Requirements:
- OpenAI-compatible request and response format.
- Support `stream: true`.
- Support tool calling.
- API key authentication using:

`Authorization: Bearer <api_key>`

### 4.2 Chaos Testing Hook

The gateway must support the following header:

`X-Tomato-Chaos: fail-provider=<name>`

When this header is provided, the gateway must treat the specified provider as failing for that request.

The gateway must successfully complete the request using fallback providers.

---

## 5. Mandatory Evaluation Test Hooks

These endpoints must be implemented with their exact paths and contracts.

Enable them using an environment flag on your deployment.

### 5.1 Create Evaluation Team

**Endpoint:**

`POST /api/eval/team`

Optional request body:

```json
{
  "rpm": 60,
  "budget_inr": 5000,
  "blocked_topics": ["politics"]
}
```

Requirements:
- Create a new team.
- Generate one API key.
- Associate the key with the team.
- Apply the supplied RPM, budget and blocked-topic settings.

Expected response:

```json
{
  "api_key": "tomato_sk_generated_key"
}
```

### 5.2 List Available Providers

**Endpoint:**

`GET /api/eval/providers`

Expected response:

```json
{
  "providers": [
    "provider_1",
    "provider_2"
  ]
}
```

The provider names returned must be the same names accepted by the chaos-testing header.

### 5.3 Automatic Model Routing

Any model name that the gateway does not recognize must be routed according to the team's routing policy.

The evaluators will send:

```json
{
  "model": "auto"
}
```

The gateway must select the appropriate provider and model based on the team's configured policy.

---

## 6. GitHub Repository Requirements

- Repository must be public.
- Repository must be created after the problem statement unlocks.
- Include implementation code.
- Include documentation.
- Include setup and deployment instructions.

---

# 7. Core Requirements

## M1. LLM Gateway

**Priority: Mandatory**

Build an OpenAI-compatible gateway supporting:

- Chat completions.
- Streaming responses using SSE.
- Tool calling.
- At least 2 real LLM providers behind one API.
- Per-team API keys.
- OpenAI-compatible request and response formats.

## M2. Routing and Resilience

**Priority: Mandatory**

Implement configurable routing policies:

1. Cheapest: Select the lowest-cost provider/model.
2. Fastest: Select the fastest provider/model.
3. Best Quality: Select the provider/model based on quality.

Implement:

- Automatic provider fallback.
- Handle HTTP 429 errors.
- Handle HTTP 5xx errors.
- Handle provider timeouts.
- Retry mechanism.
- Exponential backoff.
- Circuit breaker.

**Important:** Requests must still succeed when the chaos-testing header forces a provider failure, assuming another provider is available.

## M3. Budgets and Rate Limits

**Priority: Mandatory**

Implement:

- Per-team token budgets.
- Per-team INR spending budgets.
- Per-key requests-per-minute limits.
- Accurate token usage accounting.
- Usage accounting must match provider token counts.
- Clear HTTP 429 responses when limits are exceeded.

## M4. Semantic Cache

**Priority: Mandatory**

Implement an embedding-based semantic cache.

Requirements:

- Embedding-based similarity matching.
- Configurable similarity threshold.
- Configurable TTL.
- Isolated cache for each team.
- Cache hit-rate metric.

Prevent incorrect or unrelated responses from being served through the cache.

## M5. Guardrails

**Priority: Mandatory**

### PII Detection and Redaction

Detect and redact:

- Phone numbers.
- Email addresses.
- Aadhaar numbers.
- PAN numbers.

Redaction must happen:
- Before sending requests to LLM providers.
- Before storing request information in logs.

### Blocked Topics

- Support team-level blocked-topic policies.
- Reject requests that violate configured policies.

### JSON Schema Validation

- Support JSON-schema output validation.
- Validate generated responses.
- Automatically retry once with a repair prompt when validation fails.

## M6. Prompt Registry and Evaluations

**Priority: Mandatory**

### Prompt Registry

- Maintain versioned prompts.
- Support prompt variables.
- Track prompt versions.
- Identify the currently active version.
- Promote a prompt version without requiring a deployment.

### Evaluation System

- Maintain evaluation datasets.
- Support background evaluation jobs.
- Compare prompt v1 against prompt v2.
- Evaluate across 2 different models.
- Measure accuracy.
- Measure latency.
- Measure cost.

Generate comparison results for prompt and model evaluation.

## M7. Observability

**Priority: Mandatory**

Create a trace for every request.

Each trace should capture:

- Selected routing policy.
- Selected provider.
- Token usage.
- INR cost.
- Request latency.
- Cache hit/miss.
- Provider fallback information.

### Dashboard Requirements

Display:

- p50 latency.
- p95 latency.
- Error rate.
- Spending by team.
- Request and token usage.
- Cache hit rate.

### Async Processing

Implement:

`Gateway → Queue → Trace Store`

Trace processing must happen asynchronously and must never block the main gateway request.

## M8. Reference Application: Refund Resolution Agent

**Priority: Mandatory**

Build a Tomato refund-resolution AI agent.

Requirements:

- Implement a mock orders database.
- Build refund-resolution functionality.
- Support agent tools.
- Agent must use the Tomato gateway for all LLM interactions.
- Agent must not call LLM providers directly.
- Agent requests must generate traces.
- Agent traces must be visible in the observability dashboard.

Demonstrate a complete end-to-end refund-resolution workflow.

---

# 8. Good-to-Have Features

## G1. Admin UI

Build an administrative dashboard supporting:

- Team management.
- API key management.
- Budget management.
- Routing policy management.

## G2. Load Testing

Requirements:

- Support 50 concurrent streaming requests.
- Gateway overhead p95 must be under 50 ms.
- Exclude provider processing time from gateway overhead.
- Include load-test results in README.

## G3. Shadow Traffic

Implement:

- Send shadow traffic to a candidate model.
- Compare candidate model responses against the primary model.
- Generate a comparison report.

---

# 9. Bonus Features

Bonus features can earn up to **+30 points**.

### 9.1 MCP Server

Build an MCP server over the platform.

Example query:

"Which team spent the most yesterday?"

The MCP server should retrieve platform information and answer questions using available tools.

### 9.2 A/B Routing

- Support A/B routing.
- Compare models or routing strategies.
- Track online performance metrics.

### 9.3 Hindi PII Detection

Extend PII detection and redaction to support Hindi text.

---

# 10. Evaluation Checklist and Scoring

| Evaluation Area | What They Evaluate | Points |
|---|---|---:|
| Gateway API | OpenAI compatibility, streaming, tool calls | 15 |
| Routing and Resilience | Policies, fallback, circuit breaker under chaos tests | 15 |
| Budgets and Limits | Correct accounting, enforcement and errors | 10 |
| Semantic Cache | Hit rate, isolation, prevention of wrong answers | 8 |
| Guardrails | PII redaction, policy enforcement, schema repair | 12 |
| Prompt Registry and Evals | Versioning, comparison runs and promotion | 12 |
| Observability | Async traces, dashboard and team-wise spending | 10 |
| Reference Agent | Working end-to-end refund agent | 8 |
| Engineering | Deployment, load testing, documentation and tests | 10 |
| Bonus | Any working bonus feature | +30 |

**Total Core Score: 100 Points**

**Additional Bonus: Up to 30 Points**

---

# 11. Technical Walkthrough Expectations

The evaluation includes a 20-minute AI walkthrough of the implementation.

You should be prepared to explain the following:

### 11.1 Gateway Architecture
Where does the hot path end?

Explain:
- Request lifecycle.
- Gateway processing.
- Provider communication.
- Asynchronous trace processing.

### 11.2 Circuit Breaker
How does the circuit breaker open and close?

Explain:
- Closed state.
- Open state.
- Half-open state.
- Failure thresholds.
- Recovery mechanism.

### 11.3 Semantic Cache
How do you prevent the cache from serving incorrect answers?

Explain:
- Embeddings.
- Similarity thresholds.
- Team isolation.
- TTL.
- Cache invalidation and safety.

### 11.4 Scalability
What breaks first at 10x traffic?

Explain:
- Gateway throughput.
- Database connections.
- Redis bottlenecks.
- Queue processing.
- Provider rate limits.
- Background worker scaling.

---

# 12. Submission and Evaluation Requirements

- Complete all mandatory requirements.
- Deploy the application publicly.
- Ensure mandatory functionality works on the live link.
- Keep the GitHub repository public.
- Ensure the repository was created after the brief unlocked.
- Keep the required evaluation test hooks enabled using an environment flag.
- Verify the chaos-testing mechanism.
- Prepare for the 20-minute AI walkthrough.

---

# 13. Important Constraints

1. Development is individual (solo project).
2. No teams.
3. Any technology stack is allowed.
4. Any AI coding tool is allowed, including Cursor, Claude Code, Copilot and v0.
5. You must understand every line of code you ship.
6. Every requirement is evaluated independently.
7. Mandatory features only count if they work on the live deployment.

---

# 14. Evaluation Weightage

| Evaluation Component | Weight |
|---|---:|
| Working project and live deployment | 50% |
| 20-minute AI walkthrough | 50% |

Projects are ranked within their respective levels.

---

# 15. Project Success Criteria

The final Tomato AI Platform should demonstrate:

- A single OpenAI-compatible LLM gateway.
- Multi-provider routing.
- Automatic provider fallback.
- Circuit breaker and resilience.
- Multi-tenant API key authentication.
- Team-level budgets and rate limits.
- Embedding-based semantic caching.
- PII redaction and guardrails.
- Prompt versioning and evaluations.
- Asynchronous request tracing.
- Cost and performance monitoring.
- A working refund-resolution agent.
- Public deployment and GitHub repository.
- Complete documentation and test coverage.

**Final Objective:**

Build a reliable, secure, scalable and cost-efficient AI infrastructure platform that enables 40 product teams to access multiple LLM providers through a single gateway, with centralized control over routing, budgets, prompts, caching, guardrails and observability.
