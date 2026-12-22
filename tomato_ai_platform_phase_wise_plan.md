# Tomato AI Platform --- Phase-wise Implementation Plan

**Project:** Tomato AI Platform --- Internal LLM Gateway\
**Implementation approach:** Incremental, mock-first, real-provider
calls strictly limited\
**Backend:** Python + FastAPI\
**Database:** PostgreSQL\
**Real providers available for controlled testing:** Google Gemini and
Groq\
**Default execution mode:** Mock\
**Real API call allowance:** Maximum **3 successful or attempted
provider requests in total** across the entire application, unless the
owner deliberately changes the limit.

------------------------------------------------------------------------

## 1. Important implementation decisions

### 1.1 Mock-first development

The application must work end-to-end without calling any external LLM
provider. Build and test the gateway, routing, budgets, cache,
guardrails, prompts, traces, evaluation flow, and refund agent using
deterministic mock providers.

Mock mode is the default. It must not require provider API keys or make
network calls to Google or Groq.

### 1.2 Real-provider testing is tightly restricted

Use Google Gemini and Groq only for a very small number of final
integration checks. Do not use real providers for normal development,
automated tests, load tests, eval loops, demos, or agent conversations.

**Global limit: 3 provider-call attempts total across Google and Groq
combined.** This is not three calls per provider. For example, a
permitted test allocation could be:

  Test        Provider                            Maximum attempts
  ----------- --------------------------------- ------------------
  Check 1     Google Gemini                                      1
  Check 2     Groq                                               1
  Check 3     Either provider, only if needed                    1
  **Total**   **Both combined**                              **3**

Count an attempt before sending the outbound request. A timeout,
connection error, HTTP error, or provider rejection still consumes one
attempt. This prevents retries from silently exceeding the allowance.

If the three attempts are consumed, the application must refuse further
real-provider calls locally and return a clear error. It must not fall
back to another real provider. It may use a mock response only if the
request explicitly permits mock fallback; never disguise a mock response
as a real provider response.

### 1.3 Enforce the limit in code, not just by convention

A configuration value alone is not sufficient. Implement a persistent,
concurrency-safe call ledger in PostgreSQL.

Recommended ledger fields:

-   `id`
-   `provider_name`
-   `attempted_at`
-   `request_id`
-   `outcome` (`success`, `http_error`, `timeout`, `connection_error`,
    etc.)
-   `http_status` (nullable)
-   `model_name`
-   `is_real_call`

Before each real provider request:

1.  Start a database transaction.
2.  Lock the single global real-call quota row
    (`SELECT ... FOR UPDATE`).
3.  Check whether the current count is below the configured maximum.
4.  If the limit is reached, reject the request without contacting a
    provider.
5.  Otherwise increment/reserve the count and write the ledger entry.
6.  Commit the reservation.
7.  Only then send the provider request.

Do not refund a reserved attempt after a timeout or error. This is
deliberately conservative. Ensure every retry would pass through the
same quota check; however, **automatic retries are disabled in
real-provider test mode**.

The quota must be global across all teams, API keys, endpoints, workers,
and both providers. Do not keep the only counter in process memory or
Redis with a non-durable TTL.

### 1.4 Configuration

Use environment variables, loaded through the existing Pydantic settings
module. Keep `.env` out of Git.

Suggested `.env.example`:

``` env
# Application
APP_ENV=development
DEBUG=true
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/tomato_db

# Provider mode: mock (default) or real
LLM_MODE=mock

# Real-provider credentials (only needed when LLM_MODE=real)
GOOGLE_API_KEY=
GROQ_API_KEY=

# Hard global cap across Google + Groq combined
REAL_PROVIDER_CALL_LIMIT=3

# Real calls must be explicitly enabled as well as selecting real mode
ALLOW_REAL_PROVIDER_CALLS=false

# Keep provider retries off for the limited real-call test mode
REAL_PROVIDER_RETRIES=0

# Evaluation hooks
EVAL_ENDPOINTS_ENABLED=false
```

Expected behavior:

  -----------------------------------------------------------------------------
  `LLM_MODE`              `ALLOW_REAL_PROVIDER_CALLS`   Result
  ----------------------- ----------------------------- -----------------------
  `mock`                  `false`                       Mock provider only;
                                                        default and normal
                                                        development mode

  `mock`                  `true`                        Still mock provider
                                                        only; real mode has not
                                                        been selected

  `real`                  `false`                       Startup/configuration
                                                        validation fails or
                                                        real calls are blocked

  `real`                  `true`                        Real calls may run,
                                                        subject to the global
                                                        PostgreSQL quota
  -----------------------------------------------------------------------------

Additional safeguards:

-   Reject invalid `LLM_MODE` values at startup.
-   Never print API keys in logs, exceptions, traces, or API responses.
-   Do not include provider keys in frontend code.
-   Real-provider mode should be enabled only for the short, deliberate
    integration-test window.
-   Prefer a separate explicit test command or admin-only operation to
    spend a real call. Normal agent and eval endpoints should not spend
    the quota.
-   Do not allow a request parameter or client header to override
    `LLM_MODE`, `ALLOW_REAL_PROVIDER_CALLS`, or the global quota.
-   Do not run real-provider tests automatically in CI.

### 1.5 Secrets, credentials, and confidential data policy

-   **No secrets in the database:** Provider API keys (`GOOGLE_API_KEY`,
    `GROQ_API_KEY`), database credentials (`DATABASE_URL`), and signing/pepper
    secrets must live **only in `.env` (local) or environment/secret
    injection (deployment)** — never in PostgreSQL tables or frontend code.
-   **Keep `.env` out of Git:** Commit `.env.example` with placeholder keys
    only; `.env` is gitignored and loaded via Pydantic settings at startup.
-   **Hash-only storage for team API keys:** Never store raw team API keys
    in PostgreSQL. Store only a cryptographic hash (e.g. SHA-256 /
    HMAC-SHA256 with a server-side secret from `.env`) and a **masked
    prefix** (e.g. `tmt_...a1b2`) for UI/admin display. Return the raw key
    **once** at creation time.
-   **Mask/redact confidential data:** PII (phone numbers, emails,
    Aadhaar-like and PAN-like IDs) must be masked/redacted before sending
    prompts to providers, writing logs, or persisting traces in PostgreSQL.

------------------------------------------------------------------------

## 2. Target architecture

``` text
Client / Refund Agent
        |
        v
FastAPI OpenAI-compatible Gateway
        |
        +--> Authentication and Team Context
        |
        +--> Request Validation
        |
        +--> PII Redaction / Topic Guardrails
        |
        +--> Semantic Cache
        |
        +--> Budget and RPM Checks
        |
        +--> Routing Policy
        |       |
        |       +--> Mock Provider (default)
        |       |
        |       +--> Google Gemini Adapter (restricted real test)
        |       |
        |       +--> Groq Adapter (restricted real test)
        |
        +--> Response Normalization
        |
        +--> Usage / Cost Accounting
        |
        +--> Async Trace Event
                 |
                 v
          Queue / Worker
                 |
                 v
       PostgreSQL Trace Store

Control Plane / Admin API
        |
        +--> Teams and API Keys
        +--> Budgets and RPM
        +--> Routing Policies
        +--> Prompt Registry
        +--> Evaluation Jobs
        +--> Real-call quota status
```

### Key design rule

The gateway must depend on a provider interface, not directly on the
Google or Groq SDK. Each provider adapter translates the platform's
internal request into that provider's format and normalizes its response
back into the platform format.

The mock adapter must implement the same interface as the real adapters.
This lets the rest of the platform run unchanged in mock mode.

------------------------------------------------------------------------

## 3. Phase-wise implementation plan

The work is divided into **six phases**. The first four phases focus on
implementation; the final two focus on integration, deployment, and
submission.

## Phase 1 --- Foundation, database, authentication, and gateway skeleton

**Goal:** Get a running FastAPI application with PostgreSQL, team
isolation, API-key authentication, and the OpenAI-compatible gateway
contract.

### Tasks

1.  Create the `backend/` FastAPI project structure, `.env.example`, and
    Pydantic settings module (validating `LLM_MODE=mock` default and
    rejecting invalid modes at startup).
2.  Configure PostgreSQL with SQLAlchemy async sessions and Alembic
    migrations (including the initial migration).
3.  Add health endpoints:
    -   `GET /health/live`
    -   `GET /health/ready`
4.  Create database models:
    -   `Team`
    -   `APIKey`
    -   `UsageRecord` (or a later usage ledger)
    -   `RealProviderQuota`
    -   `RealProviderCall`
5.  Implement cryptographically secure team API-key generation.
6.  Store only a secure hash of each API key plus a masked prefix (e.g.,
    `tmt_...a1b2`); show the raw key only once at creation.
7.  Implement Bearer-token authentication and resolve the authenticated
    team.
8.  Define the OpenAI-compatible request and response schemas.
9.  Add `POST /v1/chat/completions` with a mock response first.
10. Add the evaluation hooks:
    -   `POST /api/eval/team`
    -   `GET /api/eval/providers`
11. Ensure provider names returned by `/api/eval/providers` exactly
    match the names accepted by the chaos header.
12. Add `model: "auto"` support as a policy-driven model selection
    placeholder.
13. Add unit and integration tests for health, API-key hashing/auth,
    team isolation, eval hooks, and mock `/v1/chat/completions`.

### Acceptance checks

-   The app starts and connects to PostgreSQL.
-   A team can be created and receives one API key through the
    evaluation hook when enabled.
-   Valid keys work; invalid, revoked, or unknown keys are rejected.
-   A request using `Authorization: Bearer <key>` receives a valid
    OpenAI-compatible mock response.
-   No provider API call is made in this phase.
-   Team identity is derived from the API key, not trusted from a
    client-supplied team ID.

**Real provider calls in this phase: 0.**

### Phase 1 checklist

-   [x] `backend/` FastAPI skeleton, `.env.example`, and Pydantic settings with startup validation
-   [x] PostgreSQL async session setup and initial Alembic migration
-   [x] `GET /health/live` and `GET /health/ready` endpoints
-   [x] Models: `Team`, `APIKey`, `UsageRecord`, `RealProviderQuota`, `RealProviderCall`
-   [x] Secure API-key generation, hash-only + masked-prefix storage, and one-time raw key display
-   [x] Bearer-token authentication and team isolation
-   [x] OpenAI-compatible schemas and mock `POST /v1/chat/completions` (including `model: "auto"`)
-   [x] Evaluation hooks: `POST /api/eval/team` and `GET /api/eval/providers`
-   [x] Unit and integration tests passing in mock mode (0 real provider calls)

------------------------------------------------------------------------

## Phase 2 --- Provider adapters, routing, streaming, tools, and resilience

**Goal:** Implement the provider abstraction and prove routing behavior
without spending real API calls.

### Tasks

1.  Define a common provider interface for:
    -   non-streaming chat completion
    -   streaming chat completion
    -   tool/function-call responses
    -   normalized usage metadata
2.  Implement a deterministic `MockProvider`.
3.  Implement Google Gemini and Groq adapters behind the same interface.
4.  Keep real adapters disabled unless both real-mode settings permit
    them.
5.  Implement routing policies:
    -   `cheapest`
    -   `fastest`
    -   `best_quality`
    -   explicit provider/model selection for controlled tests
6.  Implement `model: "auto"` using the authenticated team's routing
    policy.
7.  Implement fallback behavior for provider failures.
8.  Add retry/backoff and circuit-breaker logic for mock-mode
    simulations and normal policy testing.
9.  Implement `X-Tomato-Chaos: fail-provider=<name>`:
    -   force the named provider adapter to simulate failure for that
        request;
    -   route to a fallback where policy permits;
    -   ensure provider names match `/api/eval/providers`.
10. Implement SSE streaming in the OpenAI-compatible response format.
11. Implement tool-call request/response normalization.
12. Add request IDs and structured error responses.

### Important real-mode rule

In real-provider test mode:

-   Automatic retries are disabled.
-   A fallback to another real provider is disabled unless that fallback
    is explicitly selected as one of the remaining quota-controlled test
    attempts.
-   Every outbound real attempt reserves quota first.
-   Chaos tests use mock failures only. Do not spend real calls to test
    chaos behavior.

### Acceptance checks

-   Mock mode can test all routing policies.
-   Mock mode can simulate 429, 5xx, timeout, and connection failures.
-   Circuit breaker opens after configured simulated failures and closes
    after its recovery period.
-   Chaos header forces the selected mock provider to fail and the
    gateway can use a mock fallback.
-   Streaming and tool-call tests pass with mock responses.
-   Google and Groq adapters can be selected only when explicitly
    enabled.
-   The global quota blocks a fourth real attempt.

**Real provider calls in this phase: 0 for development and automated
tests. Up to 2 or 3 only during the final, manually approved provider
smoke tests.**

------------------------------------------------------------------------

## Phase 3 --- Budgets, rate limits, semantic cache, and guardrails

**Goal:** Enforce tenant-level controls and protect prompts and
responses.

### Tasks

1.  Implement per-team token budgets.
2.  Implement per-team INR spend budgets.
3.  Implement per-key requests-per-minute limits.
4.  Return clear `429` responses for exceeded limits.
5.  Track usage by team, key, provider, model, and request.
6.  Use provider-reported token usage when available. In mock mode, use
    deterministic fixture usage and clearly label it as simulated.
7.  Implement semantic caching:
    -   embedding-based similarity
    -   configurable similarity threshold
    -   configurable TTL
    -   team-scoped cache keys
    -   cache hit/miss metrics
8.  Prevent cross-team cache leakage.
9.  Redact PII before sending prompts to a provider:
    -   phone numbers
    -   email addresses
    -   Aadhaar-like identifiers
    -   PAN-like identifiers
10. Ensure logs and traces contain redacted text only.
11. Implement blocked-topic checks.
12. Add JSON-schema response validation.
13. Add one controlled repair attempt using mock mode by default. Do not
    let repair logic create additional real calls.

### Acceptance checks

-   Team A cannot read Team B's cache entries.
-   Requests over the RPM or budget limit receive a clear `429`.
-   Usage and cost records are associated with the correct team.
-   PII is redacted before provider invocation and does not appear in
    logs.
-   Blocked topics are rejected according to policy.
-   Invalid structured output triggers one repair attempt, then a clear
    validation error if still invalid.
-   Cache hit-rate metrics are visible.
-   Automated tests run without Google or Groq calls.

**Real provider calls in this phase: 0.**

------------------------------------------------------------------------

## Phase 4 --- Prompt registry, evaluations, observability, and refund agent

**Goal:** Build the platform capabilities that demonstrate practical
value to product teams.

### Tasks

#### A. Prompt registry

1.  Create versioned prompts with names, variables, and metadata.
2.  Support creating a new version without changing the currently active
    version.
3.  Add prompt activation/promotion without application deployment.
4.  Record who promoted a version and when.

#### B. Evaluation runner

1.  Store evaluation datasets and expected outcomes.
2.  Compare prompt versions across two model configurations.
3.  Measure accuracy, latency, and estimated cost.
4.  Run evaluations through mock providers by default.
5.  Make the eval runner refuse real mode; it must never consume the
    real-provider call quota.
6.  Store evaluation reports and comparison results.

#### C. Asynchronous observability

1.  Emit trace events from the gateway without waiting for trace
    persistence.
2.  Send trace events to a queue or background worker.
3.  Persist traces asynchronously.
4.  Capture:
    -   request ID
    -   team
    -   selected route
    -   provider and model
    -   input/output token counts
    -   estimated INR cost
    -   latency
    -   cache hit/miss
    -   fallback and retry information
    -   status/error category
5.  Redact sensitive content before trace events are created.
6.  Add dashboard metrics:
    -   p50 and p95 latency
    -   error rate
    -   spend by team
    -   token usage by team
    -   cache hit rate
    -   provider distribution
7.  Add a metric showing real-call attempts used and remaining.

#### D. Refund-resolution reference agent

1.  Create a small mock orders/refunds database.
2.  Implement tools such as:
    -   `get_order`
    -   `get_refund_policy`
    -   `check_refund_eligibility`
    -   `create_refund_request`
3.  Require the agent to use the gateway for every LLM interaction.
4.  Keep tool execution deterministic and test it independently.
5.  Use mock LLM responses for agent development and normal
    demonstrations.
6.  Ensure agent traces are visible in the observability dashboard.

### Acceptance checks

-   Prompt versions can be compared and promoted without deployment.
-   Evaluation reports include accuracy, latency, and cost comparisons.
-   Eval jobs do not call real providers.
-   Trace persistence does not block the chat response.
-   Dashboard shows team spend and core gateway metrics.
-   Refund agent can resolve representative mock cases.
-   The agent never calls Google or Groq SDKs directly.

**Real provider calls in this phase: 0.**

------------------------------------------------------------------------

## Phase 5 --- Integration, deployment, and end-to-end verification

**Goal:** Deploy a working platform and verify every mandatory
requirement on the live environment.

### Tasks

1.  Integrate API, database, workers, queue, and dashboard.
2.  Configure production environment variables and secrets.
3.  Deploy the backend and worker services.
4.  Deploy the frontend if a separate frontend is implemented.
5.  Run database migrations in the deployed environment.
6.  Verify health and readiness endpoints.
7.  Run all automated tests in mock mode.
8.  Verify the evaluation endpoints and exact response shapes.
9.  Verify OpenAI-compatible requests, SSE streaming, and tool calls.
10. Verify `model: "auto"` follows team policy.
11. Run chaos tests using mock provider failures.
12. Verify budgets, RPM limits, cache isolation, PII redaction, and
    blocked topics.
13. Verify prompt promotion, evaluation reports, traces, and
    refund-agent behavior.
14. Verify the global real-call quota is enforced in the deployed
    environment.
15. Run the limited manual real-provider smoke tests only after all
    mock-mode checks pass.

### Controlled real-provider smoke-test procedure

Before enabling real mode:

1.  Confirm Google and Groq keys are configured as server-side secrets.
2.  Confirm the global quota ledger is empty or its current count is
    known.
3.  Confirm the configured cap is `3`.
4.  Confirm retries are disabled.
5.  Confirm background evals, agent loops, and automated jobs cannot
    access real mode.
6.  Enable `LLM_MODE=real` and `ALLOW_REAL_PROVIDER_CALLS=true` only for
    the controlled test window.
7.  Run one small, non-streaming request against Google.
8.  Inspect the recorded ledger entry and remaining quota.
9.  Run one small, non-streaming request against Groq.
10. Inspect the recorded ledger entry and remaining quota.
11. If necessary, use the final one attempt for a single targeted
    verification. Do not spend it on a test that can be performed with
    mocks.
12. Disable real mode immediately after the smoke tests.

**Maximum real-provider call attempts across the whole project: 3
total.**\
**Normal automated, integration, load, eval, and demo tests: 0 real
calls.**

If the provider request is attempted and fails, it still consumes one of
the three attempts. Do not rerun it automatically.

------------------------------------------------------------------------

## Phase 6 --- Performance, documentation, demo, and submission

**Goal:** Make the implementation easy to evaluate and explain.

### Tasks

1.  Run load tests using mock providers only.
2.  Test the target of 50 concurrent streaming requests.
3.  Measure gateway overhead separately from simulated/provider latency.
4.  Document p50/p95 latency, error rate, throughput, and cache hit
    rate.
5.  Identify the first likely bottleneck at 10x traffic.
6.  Complete the README:
    -   architecture diagram
    -   setup instructions
    -   environment variables
    -   API examples
    -   mock versus real mode
    -   quota enforcement design
    -   test commands
    -   deployment URL
    -   performance results
7.  Add screenshots and a short demo recording.
8.  Prepare the 20-minute walkthrough:
    -   hot-path boundaries
    -   circuit-breaker open/close behavior
    -   cache correctness and wrong-answer prevention
    -   tenant isolation
    -   quota enforcement
    -   first bottleneck at 10x traffic
9.  Verify the public repository contains no `.env`, API keys, or
    sensitive logs.
10. Complete the final M1--M8 checklist.

### Optional bonus work --- only after mandatory requirements pass

-   MCP server for questions such as "Which team spent the most
    yesterday?"
-   A/B routing with online metrics.
-   Shadow traffic and comparison report.
-   Hindi PII detection.
-   More complete admin UI.

Do not sacrifice mandatory functionality or stability for bonus
features.

**Real provider calls in this phase: 0.**

------------------------------------------------------------------------

## 4. Real-provider call policy --- single source of truth

This table is the project-wide policy. Every developer, test, worker,
and endpoint must follow it.

  ---------------------------------------------------------------------------
  Activity                 Provider mode                  Real calls allowed?
  ------------------------ --------------------- ----------------------------
  Local development        Mock                                            No

  Unit tests               Mock                                            No

  API integration tests    Mock                                            No

  Routing/fallback/chaos   Mock                                            No
  tests                                          

  Streaming/tool-call      Mock                                            No
  tests                                          

  Budget and RPM tests     Mock                                            No

  Cache and guardrail      Mock                                            No
  tests                                          

  Prompt evaluation jobs   Mock                                            No

  Refund agent             Mock                                            No
  development/demo                               

  Load/performance tests   Mock                                            No

  Google smoke test        Real                             At most 1 attempt

  Groq smoke test          Real                             At most 1 attempt

  One optional targeted    Real                             At most 1 attempt
  verification                                   

  **Project-wide total**   **Google + Groq             **At most 3 attempts**
                           combined**            
  ---------------------------------------------------------------------------

### Required safeguards

-   The default must always be `LLM_MODE=mock`.
-   Real mode requires both `LLM_MODE=real` and
    `ALLOW_REAL_PROVIDER_CALLS=true`.
-   The persistent PostgreSQL quota ledger is authoritative.
-   Reserve quota before sending a provider request.
-   Count failed attempts and timeouts.
-   Disable retries in real mode.
-   Do not allow automatic real-provider fallback.
-   Do not allow eval jobs or agents to spend the real-call quota.
-   Do not let client-supplied request fields change provider mode or
    quota.
-   Expose quota status to administrators without exposing credentials.
-   After the smoke tests, switch back to mock mode.

------------------------------------------------------------------------

## 5. Suggested repository structure

``` text
tomato-ai-platform/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── chat.py
│   │   │   │   ├── eval.py
│   │   │   │   ├── teams.py
│   │   │   │   ├── prompts.py
│   │   │   │   ├── traces.py
│   │   │   │   └── health.py
│   │   │   └── dependencies/
│   │   │       └── auth.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   └── security.py
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   └── session.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── gateway.py
│   │   │   ├── routing.py
│   │   │   ├── budgets.py
│   │   │   ├── cache.py
│   │   │   ├── guardrails.py
│   │   │   ├── prompts.py
│   │   │   ├── evaluations.py
│   │   │   └── tracing.py
│   │   ├── providers/
│   │   │   ├── base.py
│   │   │   ├── mock.py
│   │   │   ├── google.py
│   │   │   └── groq.py
│   │   ├── workers/
│   │   └── agents/
│   │       └── refund_agent/
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── contract/
│   ├── alembic/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── App.tsx
│   ├── public/
│   ├── package.json
│   └── tsconfig.json
├── .env.example
├── .gitignore
├── .pre-commit-config.yaml
├── docker-compose.yml
└── README.md
```

This is a target structure, not a requirement to create every file on
Day 1. Add modules only when their phase begins. Keep `.env` (secrets and
local overrides) out of Git.

------------------------------------------------------------------------

## 6. Development and testing rules

1.  Implement one small feature at a time.
2.  Write unit tests alongside each feature.
3.  Keep provider-specific code inside `app/providers/`.
4.  Keep business logic in services, not route handlers.
5.  Use PostgreSQL migrations for schema changes.
6.  Use deterministic mock responses so tests are repeatable.
7.  Keep mock usage/cost clearly marked as simulated.
8.  Do not make real provider calls just to check whether a feature
    works.
9.  Do not log raw prompts, API keys, or unredacted PII.
10. Keep the hot path short; send trace persistence and other
    non-critical work to background processing.
11. Make team isolation explicit in database queries and cache keys.
12. Do not claim a feature is complete until its acceptance checks pass.

### Useful test categories

-   **Unit:** provider adapters, routing rules, redaction, budget
    calculations.
-   **Contract:** OpenAI-compatible request/response shape, SSE events,
    tool-call shape.
-   **Integration:** FastAPI + PostgreSQL + mock provider.
-   **Resilience:** simulated timeout, 429, 5xx, circuit breaker, chaos
    header.
-   **Security:** API-key hashing, team isolation, PII redaction, secret
    handling.
-   **Performance:** concurrent requests with mock provider only.

------------------------------------------------------------------------

## 7. Final mandatory acceptance checklist

-   [ ] OpenAI-compatible `POST /v1/chat/completions`
-   [ ] Bearer API-key authentication and team isolation
-   [ ] Streaming SSE support
-   [ ] Tool/function-call support
-   [ ] At least two provider adapters: Google and Groq
-   [ ] Mock provider is the default
-   [ ] `model: "auto"` follows team routing policy
-   [ ] `/api/eval/team` returns a team API key when enabled
-   [ ] `/api/eval/providers` returns exact supported provider names
-   [ ] Chaos header works with simulated failures and fallback
-   [ ] Cheapest, fastest, and best-quality routing policies
-   [ ] Timeout, 429, 5xx, retry policy, and circuit breaker behavior
-   [ ] Per-team token and INR budgets
-   [ ] Per-key RPM limits and clear 429 responses
-   [ ] Provider usage accounting where available
-   [ ] Embedding-based semantic cache, TTL, threshold, and team
    isolation
-   [ ] PII redaction before provider calls and in logs
-   [ ] Blocked-topic checks
-   [ ] JSON-schema validation and one repair attempt
-   [ ] Versioned prompt registry and promotion
-   [ ] Evaluation comparison across prompt versions and two model
    configurations
-   [ ] Async traces with route, provider, usage, cost, latency, cache,
    and fallback
-   [ ] Dashboard metrics including p50/p95, errors, and team spend
-   [ ] Refund agent with mock order tools using only the gateway
-   [ ] Real-provider call ledger with a hard global cap of 3 attempts
-   [ ] Automated tests, load tests, and demos use mock mode only
-   [ ] Live deployment and public GitHub repository
-   [ ] README and 20-minute walkthrough ready

------------------------------------------------------------------------

## 8. Immediate next step

Start with **Phase 1 only**:

1.  Complete the FastAPI and PostgreSQL foundation.
2.  Add the Team and APIKey models.
3.  Implement key generation, hashing, and Bearer authentication.
4.  Add the OpenAI-compatible chat endpoint returning a deterministic
    mock response.
5.  Add tests for valid, invalid, revoked, and cross-team API keys.

Do not integrate Google or Groq yet. First make the application fully
testable with mocks. The provider adapters and the quota gate come in
Phase 2, and the only real calls should be the manually approved smoke
tests after the rest of the system is working.
