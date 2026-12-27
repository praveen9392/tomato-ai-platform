# Tomato AI Platform — Problem-Statement Submission Compliance Audit

> Last updated: 2026-12-27 (+05:30, date-level — `Get-Date` was shell-permission-denied in this session)

> Audit type: urgent submission-compliance audit against the problem statement the user pasted, cross-checked against `docs/Problem_statement.md` in-repo.
> **Drift note (source of truth):** the user-pasted statement and `docs/Problem_statement.md:1-536` agree in substance. Two location drifts: the in-repo statement lives at `docs/Problem_statement.md` (not repo root), and the phase plan lives at `docs/tomato_ai_platform_phase_wise_plan.md` (not repo root). The pasted statement adds submission-hygiene detail not spelled out in the in-repo file (incognito live link staying up to 31 Jan, `README.md` + `ARCHITECTURE.md` contents, "built it myself, understand every line" honesty note, scoring table §10 of the in-repo file at `docs/Problem_statement.md:412-427` matches the pasted rubric). This report audits against the union, treating the pasted text as primary where they differ.
> Current branch (from `.git/HEAD:1`): `feat/phase-5-6-ui-e2e-verification` @ `6a0bff0…` (`.git/refs/heads/feat/phase-5-6-ui-e2e-verification:1`); local `main` @ `6d3ecd3…` (`.git/refs/heads/main:1`) — a **different** commit. Remote (`/.git/config:8-10`): `https://github.com/praveen9392/tomato-ai-platform.git`.
> Mock mode only was used for every judgement below. 0 real provider calls were made. `.env` was never read; secrets, where mentioned, are masked. Shell was permission-denied in this session (see §8) — git-history, tracked-file, and tool-execution claims that need shell are marked **unverifiable** with the exact command for the user, never guessed.

---

## 1. Submission verdict

### Verdict: **NOT READY to submit today (2026-12-27, deadline 23:59 IST)**

The backend core genuinely implements most of M1–M8 in mock mode (see §4), and several of today's fixes from the prior full-application audit are real. But submission itself — not just demo code — currently fails on mechanics the brief explicitly gates on (`docs/Problem_statement.md:480-501`: deploy publicly, mandatory features count only on the live deployment, repo public and created after unlock, eval hooks enabled on the deployment):

**Top submit-blockers, ordered by submit-blocking severity:**

1. **[Blocker] No public deployment exists in the repo.** No `Dockerfile`, compose file, `Procfile`, or any Vercel/Render/Fly/Railway config anywhere (glob over the repo finds only `backend/pyproject.toml`); no live URL appears in any doc (grep for hosted domains in `docs/` finds only provider API URLs). The only run modes evidenced are localhost dev servers: Vite on `5173` (`frontend/vite.config.ts:7`, `frontend/package.json:7`) and uvicorn implied by `docs/development/setup.md:8`. A laptop-localhost link fails "live link works incognito + stays up to 31 Jan" outright, and per `docs/Problem_statement.md:500` mandatory features only count on the live deployment. Exact deploy steps are in §9-P0.
2. **[Blocker] Frontend and backend must be served same-origin, and nothing does that today.** The frontend calls only relative paths (`frontend/src/api.ts:24` `fetch(url)`, `frontend/src/App.tsx:151` `/health/ready`), and the dev-only Vite proxy covers `/v1` + `/health` but **not `/api`** (`frontend/vite.config.ts:9-10`). A static-host frontend on a separate origin would call its own origin for `/v1/...` and 404; CORS meanwhile allows only `http://localhost:5173` (`backend/app/main.py:47`). Deployment must put frontend+backend behind one origin/reverse-proxy (or add env-driven CORS + an API base URL — a code change, §9).
3. **[Blocker] `main` is not the current branch.** Submission/default-branch risk: `.git/HEAD:1` is `feat/phase-5-6-ui-e2e-verification`, and local `main` points at a different commit than the feature branch. If the evaluator clones the default branch, they may get a stale tree. Merge/push the feature branch to `main` and verify the remote default branch before submitting (§9-P0). Ancestry could not be verified — shell denied.
4. **[Blocker] No root `README.md` and no root `ARCHITECTURE.md`.** Glob finds only `frontend/README.md:1-3` ("Reserved for the Admin UI … (upcoming milestones)" — stale; a full console exists) and scattered `docs/` pages. The submission checklist requires README (setup, `.env.example`, test logins, feature status, AI-usage log, load numbers) and ARCHITECTURE.md (diagram, data model, trade-offs). `docs/deployment/deployment-process.md:1-5` is a 3-step stub; `docs/architecture/system-overview.md:1-8` is 4 bullets. Evaluators/graders looking at the repo root will score Engineering/documentation near zero today.
5. **[Blocker] Two previously-"fixed" quota protections regressed/stay broken in current code** (details §6): (a) `REAL_PROVIDER_CALL_LIMIT` default is now **10** with bound `le=10` (`backend/app/core/config.py:21`) — if the env var is unset on a deployment, the lifetime real-call cap is 10, not 3, contradicting the brief's cap and `docs/development/configuration.md:6` ("bounded `0..3`"); the repo test expecting `>3` rejection (`backend/tests/test_security_and_health.py:28-32`) statically must fail. (b) The eval runner **lost/has no real-mode refusal** and calls providers directly via `ProviderFactory.create_all()` (`backend/app/services/eval_runner_service.py:126-147`), bypassing gateway quota entirely in real mode; its own test expects 422 (`backend/tests/test_phase4.py:158-170`) and statically must fail (adapters raise 503, not 422, when real mode lacks the allow-flag). The refund agent likewise still has **no mock-only lock** (`backend/app/services/refund_agent_service.py:49-55`) — B3 from the prior audit is **not fixed**. All three are safe only while the deployment stays `LLM_MODE=mock`, which the submit checklist must guarantee — but the code+tests as shipped no longer prove it.
6. **[Blocker] Migration/model drift on `mock_orders`:** the model now declares a composite PK `(order_id, team_id)` (`backend/app/models/refund.py:25-28`), but the only migration creating the table still declares PK `order_id` alone (`backend/alembic/versions/56bf736c9b39_add_phase4_tables.py:124`) and no later migration changes it (head is `f170e24fd09b_add_api_key_expires_at`, chain §5). A from-empty `alembic upgrade head` deployment therefore gets the **old global PK**: the second team's seed insert (code now correctly checks by team first, `backend/app/api/refund_agent.py:97-107`) will attempt a duplicate global `order_id` and fail at commit with an unhandled `IntegrityError` → 500. The B1 "steal" is fixed in Python logic; the deployed-schema half is not. Needs one new Alembic revision changing the PK/FK to composite.

Everything else in §4 is score loss, not submit-blocking. With the §9-P0 list done (estimated 3–5 focused hours including deployment), this becomes submittable.

### Score estimate (summary — full table §2)

**Estimated 59/100 core if deployed correctly in mock mode today without the fixes; ≈0–20 if the live link is dead/localhost; +0 bonus.** The single largest controllable losses are deployment/docs (Engineering 3/10), fabricated trace fields (Observability 5/10), and the eval-runner regressions (Prompt/evals 6/12).

### What is genuinely working (verified in current code, credited in scores)

- OpenAI non-streaming shape is field-exact (`backend/app/schemas/chat.py:75-91`); mock SSE chunks + `[DONE]` are well-formed (`backend/app/providers/mock.py:114-138`); chaos fallback works in mock mode on both paths (`backend/app/services/gateway_service.py:92-97,228-235`, tests §3).
- Team identity always derives from the Bearer key hash, never a client team id (`backend/app/services/authentication.py:43-52`); eval-team `rpm`/`budget_inr`/`blocked_topics` are stored and enforced (§3).
- Quota reserve-before-send inside `SELECT … FOR UPDATE` with commit-before-call is intact (`backend/app/services/quota_service.py:37-63`, `gateway_service.py:107-121`) — the cap *value* regression above is a config default bug, not a ledger-design bug.
- Prior B1 seed-steal logic fix and composite-PK model are real (`backend/app/api/refund_agent.py:97-107`, `backend/app/models/refund.py:25-28`); prior B2 `DATABASE_URL` JWT fallback is gone (`backend/app/core/security.py:50-52` uses `settings.JWT_SECRET`) — replaced by a different, still-serious default-secret problem (§6).
- New JWT key-management endpoints exist and back the UI "Generate API Key" flow (`backend/app/api/auth.py:151-220`, `frontend/src/App.tsx:946-1024`) — the login-strands-keyless-user dead end is mitigated (§6, §4-G1).

Deferred (not audited as phases): this report audits the **problem statement as a whole submission**, not plan Phases 1–6 separately; per-phase gate language from prior reports is superseded by §1/§9 here.

---

## 2. Scoring estimate table (rubric: `docs/Problem_statement.md:412-427`)

Estimate basis: code-as-read today (2026-12-27 disk), **assuming a correctly deployed mock-mode instance** (env flags §9 set, same-origin frontend) and automated tests hitting the contract in §3. "To full points" = smallest change that closes the gap.

| Rubric area | Est. | Evidence (short) | To full points |
|---|---:|---|---|
| Gateway API (15) | **10** | Non-stream shape exact (`schemas/chat.py:83-91`); SSE mock ok (`mock.py:114-138`); tools non-stream first-tool-only (`mock.py:63-77`); streaming tool deltas absent in mock+Groq (`mock.py:103-138`, `groq.py:139-171`); error bodies flat `{error,detail,request_id}`, not OpenAI nested (`main.py:98-105`) | Streaming tool-call deltas in mock; OpenAI-shaped error envelope; usage chunk on stream |
| Routing & Resilience (15) | **11** | Policies implemented (`routing_service.py:17-66`) but cheapest==fastest==groq in catalog (`:18-19`) so policies indistinguishable; fallback/chaos/retry/breaker work in mock (`gateway_service.py:174-210`, `resilience.py:13-82`); no API/UI to set an eval team's policy (`schemas/evaluation.py:4-9` has no policy field) | Distinct catalog metrics + policy-setter endpoint; document policy in README |
| Budgets & Limits (10) | **6** | Token budget projected + RPM 429 real (`governance_service.py:38-87`); INR budget **not projected** — only past spend checked (`:83-87`); stream usage fabricated from chunk count (`gateway_service.py:275-289`); cache hits record no usage (`gateway_service.py:164-167` route returns before `record_usage`) | Project INR pre-flight like tokens; record cache-hit usage row (0-cost) or document |
| Semantic Cache (8) | **5** | Team-isolated dict, threshold/TTL config (`config.py:32-33`), numeric+params guards (`semantic_cache.py:99-157`); "embeddings" are lexical hash vectors, not semantic models (`:17-40`); metrics counters are **global**, not per-team (`api/gateway.py:117-124`); dashboard cache rate comes from traces which always record `False` (§4-M7) | Per-team metrics; surface hit-rate in dashboard from cache counters; cap entries per team |
| Guardrails (12) | **8** | All 4 PII patterns incl. lowercase PAN + spaced/intl phone, redacted pre-provider on both paths incl. tool args (`guardrails_service.py:11-53`, `gateway_service.py:142-143`); blocked topics per-team (`guardrails_service.py:56-67`); JSON-schema validator + exactly-one mock repair (`guardrails_service.py:178-223`). **But** trace previews bypass the strong redactor on original text with a weaker pattern set (`api/gateway.py:61`, `observability_service.py:18-35`) | Single redactor for traces (reuse `redact_pii` + `tomato_sk_`); validate streamed JSON too |
| Prompt Registry & Evals (12) | **6** | Version/promote/active-tracking works (`prompt_service.py:11-94`); eval compares v1/v2 × 2 models with accuracy/latency/cost (`eval_runner_service.py:49-172`). Gaps: variables only `{{input}}` substituted in evals (`:63`), gateway never renders active prompts (no prompt field `schemas/chat.py:54-64`); `created_by`/`promoted_by` client-spoofable (`api/prompts.py:49,89`); eval run is a **synchronous** request, not background; **real-mode refusal missing** (§6) | Auth-derived actor; gateway prompt render or honest docs; background job or rename claim; restore refusal guard |
| Observability (10) | **5** | Async bounded queue→worker→Postgres pipeline real (`observability_service.py:57-166`, `main.py:29-35`); dashboard UI renders p50/p95/error/spend/provider (`App.tsx:669-723`). Gaps: trace `cost/cache/fallback/retry` fabricated (`api/gateway.py:102-110`), provider inferred from model substrings (`:91-97`), **streams emit no trace**, no routing-policy field in trace schema (`observability_service.py:38-54`) | Return routing metadata envelope from `GatewayService`; emit stream traces; store spend from usage estimate |
| Reference Agent (8) | **5** | Tools exist+deterministic (`refund_tools.py:10-129`); LLM only via gateway (`refund_agent_service.py:49-55`); traces emitted on success (`:76-90`). Gaps: seed breaks on migration-built DBs (Blocker 6); agent has no mock-lock (B3); `gateway_provider` inferred like gateway route (`:68-75`); no LLM tool-calling loop (tools are Python calls, chat req has no `tools` `:27-47`) | Composite-PK migration; mock-lock; keep deterministic design but document it as workflow-not-loop |
| Engineering: deployment/load/docs/tests (10) | **3** | 47 test functions exist (§8); CI with PG service (`ci.yml:17-55`). Gaps: no deployment artefacts, no root README/ARCHITECTURE, load script has no `__main__`/recorded numbers (`load_test_streaming.py:28-48`), two tests statically predicted failing (§8), stray real-call script `backend/test.py:1-24` | §9-P0 docs+deploy; run & record load test; delete `backend/test.py` |
| **Core total** | **59/100** | Range ≈55–63 depending on grader strictness on error shapes/policy indistinguishability | — |
| Bonus (up to +30) | **0** | MCP server: no matches in `backend/app` (grep `mcp` clean). A/B online routing: none. Hindi PII: no Devanagari handling in `guardrails_service.py:11-17` patterns. G3 shadow traffic: none (§4) | Any one working bonus (e.g. read-only MCP "spend by team" tool) is the cheapest +points available post-submit |

**Live-link cap warning:** `docs/Problem_statement.md:500` — "Mandatory features only count if they work on the live deployment." If evaluators' automated tests run against a dead/localhost URL, expect the Gateway/Routing/Budgets/Cache/Guardrails contract points above to collapse toward 0 regardless of code quality, i.e. a 59-point codebase can score like a ~15-point submission. Deployment is therefore worth more than any single code fix in §9.

---

## 3. Required-contract checklist (exactness matrix)

Live evidence cited from the parent session's browser simulation is **re-verified in code** below; nothing here was re-executed against a server in this audit (shell denied; §8).

| # | Contract item | Status | Evidence (file:line / test) | Gap / risk |
|---|---|---|---|---|
| C1 | `POST /v1/chat/completions` non-stream OpenAI shape: `id/object/created/model/choices[].message/usage/finish_reason` | ✅ Done | `backend/app/schemas/chat.py:75-91` (`object="chat.completion"`, `ChatChoice{index,message,finish_reason}`, `UsageInfo`); mock fills all (`mock.py:81-101`); defaults `model="auto"` (`chat.py:57`) | OpenAI also sends `system_fingerprint` (optional — fine). Error responses are **not** OpenAI-shaped (C4) |
| C2 | `stream:true` SSE: `chat.completion.chunk` deltas + `[DONE]` | ⚠️ Partial | Mock: chunk payloads + final + `data: [DONE]` (`mock.py:114-138`), route `media_type="text/event-stream"` (`api/gateway.py:48-60`); test asserts `[DONE]` (`test_security_and_health.py:130-141`, `test_gateway.py:210-224`). Real Gemini/Groq "stream" = buffered single-chunk emit (`gemini.py:197-231`, `groq.py:139-171`), self-noted `docs/releases/known-issues.md:3` | Honest in mock (evaluator mode). No `stream_options.include_usage` field in schema (`chat.py:54-64`) — silently ignored; streaming usage instead fabricated in service (M3) |
| C3 | Tools param round-trip (non-stream) | ⚠️ Partial | Mock: only `request.tools[0]`, args=`{"query": last_user}`, `finish_reason="tool_calls"`, `content=None` (`mock.py:63-77`). Gemini parse (`gemini.py:159-169`) + Groq parse (`groq.py:73-83`) exist but run **outside** the adapters' try blocks (`gemini.py:126-145`, `groq.py:119-137`) → malformed upstream JSON/`int()` raises raw 500, no fallback, quota row stuck `reserved` | Multi-tool requests lose tools 2..n in mock; evaluator checking second tool or exact args (e.g. `order_id`) will mismatch. Wrap parse in `ProviderError` (§6) |
| C4 | Tools in streaming | ❌ Missing | Mock stream ignores `request.tools` entirely (always content chunks, `finish_reason="stop"` — `mock.py:103-138`). Gemini stream emits one chunk carrying `tool_calls` (`gemini.py:211-212`); Groq stream drops tool calls (`groq.py:148-161`) | `stream:true` + tools (the exact combo in the brief §4.1) returns plain text in the mode evaluators run. Highest-value Gateway fix after deployment |
| C5 | `Authorization: Bearer <key>`; missing/malformed/invalid/revoked → 401 | ⚠️ Partial | Parsing + team-from-key (`authentication.py:43-52`), revoked filtered by `is_active` (`team_repository.py:22`), `AuthenticationError` is 401 (`exceptions.py:12-18`); missing-key test (`test_gateway.py:142-149`), valid/invalid unit (`test_security_and_health.py:45-58`), revoked (fake repo `:163-186`) | (a) Error body is flat `{error,detail,request_id}` (`main.py:98-105`), not OpenAI `{error:{message,…}}` — strict SDK clients may choke while status-code checks pass. (b) Scheme match is case-sensitive `startswith("Bearer ")` (`authentication.py:43`) — RFC-wise should be case-insensitive. (c) **Expired keys are accepted**: `expires_at` is never checked in auth (grep: only written/read in `api/auth.py:125-198`, `models/api_key.py:29`) — keys minted with expiry via `/v1/auth/keys` never expire |
| C6 | Chaos `X-Tomato-Chaos: fail-provider=<name>` → request still succeeds via fallback (mock mode) | ✅ Done (mock) | Parse (`routing_service.py:69-78`); validated against routing registry (`gateway_service.py:70-76`); forced failure before quota (`:92-97` non-stream, `:228-235` stream) then loop continues (`:175-206`); tests: non-stream fallback (`test_gateway.py:193-200`), stream chaos (`test_security_and_health.py:130-141`) | In **real** mode both paths intentionally re-raise instead of falling back (`gateway_service.py:205-206`, `:230-234`) — defensible under the internal no-cross-real-fallback policy, but it contradicts the external brief §4.2 if ever tested live in real mode. Deployment must stay mock (§9) |
| C7 | Chaos with unknown provider name | ⚠️ Partial | Unknown vs registry → `PolicyViolationError` 403 (`gateway_service.py:73-75`) | Brief only promises names from `/api/eval/providers` work — those do (C8). An automated probe with a bogus name expecting "ignored → 200" would get 403. Defensible; document in README |
| C8 | `GET /api/eval/providers` → `{"providers":[...]}` names == chaos names | ✅ Done (when enabled) | Route + flag gate (`api/evaluation.py:21-48`); names from `RoutingService().list_provider_names()` = factory keys (`routing_service.py:33-35`, `factory.py:14-27` → `["gemini","groq"]` in both modes); exact-list test (`test_gateway.py:162-164`); live sim returned `["gemini","groq"]` unauthenticated | Unauthenticated by design when flag on (evaluator requirement). `mistral` in routing catalog (`routing_service.py:20`) is **not** listed — chaos `fail-provider=mistral` → 403 (C7). Dead Mistral adapter exists (`providers/mistral.py:24`) never built by factory (`factory.py:27`) |
| C9 | `POST /api/eval/team` optional `{rpm,budget_inr,blocked_topics}` → `{"api_key"}`; settings actually applied | ✅ Done (when enabled) | Exact path/response (`api/evaluation.py:31-40`, `schemas/evaluation.py:12-15`); defaults `rpm=60, budget_inr=5000, blocked=[]` (`schemas/evaluation.py:7-9`); stored on team (`services/team_service.py:22-29` → `repositories/team_repository.py:40-45`); blocked enforced per-team (`guardrails_service.py:56-67` via team loaded from key); rpm enforced per-key from `team.rpm_limit` (`gateway_service.py:146-148`); body optional (`payload or EvalTeam…()` `evaluation.py:33,39`) | Returns 200 (not 201) — matches brief example. No `routing_policy`/`token_budget` fields exist in the payload schema, so evaluators cannot set policy/budget tokens via this hook (see C10). Flag must be `EVAL_ENDPOINTS_ENABLED=true` on the deployment or both hooks 404 (`evaluation.py:22-23`) — `.env.example:19` ships it `false` |
| C10 | Any unknown model (they send `"auto"`) routes by team policy; explicit known model respected; response `model` sane | ⚠️ Partial | Policy path for any non-supported model incl. `auto` (`routing_service.py:43-66`), invalid policy → 403 (`:52-53`); explicit supported model first candidate (`:44-50`); response model = candidate model (`mock.py:53,84`); policy test (`test_security_and_health.py:104-114`) | **cheapest and fastest both select groq** with current catalog (`routing_service.py:18-19`: groq cheapest *and* fastest) — only `best_quality` differs (gemini). A grader test "set policy fastest ≠ cheapest outcome" cannot pass. Also no endpoint/UI to change a team's policy (§4-G1), so black-box policy testing beyond default `cheapest` is impossible for evaluators |

---

## 4. M1–M8 deep verification + G1–G3/bonus

Status key: ✅ works in running app (code path complete), ⚠️ partial, ❌ missing/stub. "Test evidence" counts executed-test *existence* by static read (47 test functions total, §8) — this session executed none (shell denied).

### M1 Gateway (brief §4.1, §7-M1)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| OpenAI-compatible chat completions | ✅ | `schemas/chat.py:54-91`, `api/gateway.py:27-114`; live sim: fresh eval key chat 200 with usage | Error envelope flat, not OpenAI-nested (C5) |
| SSE streaming | ⚠️ | Mock both providers (`factory.py:15-26` two named mocks; `mock.py:103-138`); route (`api/gateway.py:39-60`) | Streaming tools missing (C4); real adapters buffer-then-emit (`gemini.py:203`, `groq.py:145`) — honest limitation in `docs/releases/known-issues.md:3` but graders in real mode would see one big chunk |
| Tool calling across ≥2 providers behind one API | ⚠️ | Non-stream: mock first-tool (`mock.py:63-77`), Gemini (`gemini.py:98-110,159-169`), Groq (`groq.py:61-64,73-83`); normalization to one schema (`schemas/chat.py:13-18`) | Parse-unwrapped 500s (C3); stream tools (C4). Provider SDKs only inside `app/providers/` ✅ (grep: httpx imports only there) — except stray `backend/test.py` outside the app (§6) |
| ≥2 real providers | ⚠️ | Gemini + Groq adapters inert unless `LLM_MODE=real` **and** `ALLOW_REAL_PROVIDER_CALLS` (`gemini.py:48-56`, `groq.py:43-51`); both gates also in settings validator (`config.py:35-40`) | Unverifiable live (0 real calls rule); Groq default model `openai/gpt-oss-120b` (`groq.py:26`) vs mock default `llama-3.1-8b-instant` (`factory.py:23`) — response model differs mock vs real for same provider |
| Per-team API keys | ✅ | Hash-only (`security.py:14-22`, `models/api_key.py:27`), team-from-key (`authentication.py:48-52`) | Bare SHA-256, no pepper/HMAC (prior M-S1, still: `security.py:16`) |

### M2 Routing & resilience (brief §7-M2)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Policies cheapest/fastest/best_quality | ⚠️ | Catalog+sort (`routing_service.py:17-66`) | cheapest≡fastest outcome (C10); policy unsettable via API/UI |
| Fallback on 429/5xx/timeout/connection | ✅ (mock) | Mock simulation modes reachable directly (`mock.py:36-44`, tested `test_providers_resilience.py:39-54`) and via chaos; adapters map timeout→504/HTTP→status/transport→502 (`gemini.py:135-143`, `groq.py:128-136`); gateway loop falls through candidates (`gateway_service.py:175-206`) | Non-`ProviderError` parse failures don't fall back (C3) |
| Retry + exponential backoff | ✅ (bounded) | `retry_async` jittered backoff, forced 0 in real (`resilience.py:62-82`); gateway uses `max_retries=1` mock / `0` real (`gateway_service.py:115-118`) | Base delay 0.01s (`resilience.py:66`) — effectively instant retry; fine for mock grading, weak as a resilience demo |
| Circuit breaker open/close | ✅ (in-process) | State machine closed→open→half-open→closed (`resilience.py:13-59`, threshold 3 / recovery 30s hard-coded `:18-19` — no settings); per-provider breakers on app-singleton service (`gateway_service.py:47-56`, `api/gateway.py:18-24`); cross-request persistence test (`test_security_and_health.py:144-159`) | State is per-process memory: multi-worker/multi-instance deployments diverge; half-open allows **unlimited** concurrent probes (`resilience.py:46` returns True for all in half-open) |
| Chaos-on success | ✅ mock / ⚠️ real | C6 | Real-mode contradiction (C6) — deployment stays mock |

### M3 Budgets, RPM, usage (brief §7-M3)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Per-team token budget | ✅ | Projected check pre-provider (`governance_service.py:77-81`), both paths via `_preflight_governance` (`gateway_service.py:134-145,161,222`) | Estimate = word count (`gateway_service.py:144`) — crude but enforced |
| Per-team INR budget | ⚠️ | Stored + checked (`governance_service.py:83-87`); eval-team value applied (C9) | **No projection**: only already-recorded spend checked, so one (or N concurrent) requests overshoot arbitrarily; at mock rates (₹0.01–0.015/1k, `governance_service.py:17-22`) a black-box grader needs thousands of requests to trip a ₹5000 budget — likely reads as "INR budget doesn't work" |
| Per-key RPM | ✅ | `api_key_id` plumbed from auth (`authentication.py:49-51`) → limiter key (`gateway_service.py:146-148`); limit value is the team's (`team.rpm_limit`); endpoint test 429 (`test_phase3…:127-148`) | In-memory per process (`governance_service.py:31-55`); buckets never evicted (unbounded key growth, minor) |
| Clear 429s | ✅ | `RateLimitOrBudgetError` 429 (`exceptions.py:30-36`), central envelope (`main.py:98-105`) | Flat shape (C5) |
| Usage == provider token counts | ⚠️ | Non-stream: records provider-returned usage verbatim (`gateway_service.py:188-198`), mock labelled simulated (`governance_service.py:108,121` `is_simulated`) | Mock "provider tokens" are themselves fabricated (`mock.py:79-80`: words×2, completion=12 always). Stream: prompt=words, completion=chunk count (`gateway_service.py:275-289`) ≠ any provider count. Cache hits record **no** usage row |

### M4 Semantic cache (brief §7-M4)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Embedding-based similarity | ⚠️ | 128-dim L2-normalized vectors + cosine (`semantic_cache.py:17-45`) | Vectors are **lexical** (token + char-trigram hashing with signs, `:24-35`), not semantic embeddings from a model — paraphrases with disjoint vocabulary miss; identical/near-identical prompts hit. Judged against the brief's wording ("embedding-based") this is a partial: the mechanism is embedding-shaped, the semantics are word-overlap |
| Configurable threshold + TTL | ✅ | Settings fields bounded (`config.py:32-33` threshold∈[0,1], TTL≥1), default 0.85/300s | Missing from `.env.example` (drift §5) |
| Per-team isolation | ✅ | Entries keyed by team UUID (`semantic_cache.py:89,107,141-157`); isolation+TTL+threshold test (`test_phase3…:227-265`) | Metrics counters global across teams (`:90-91,159-170`; endpoint ignores team `api/gateway.py:117-124`) — aggregate hit counts leak across tenants (low severity) |
| Hit-rate metric | ⚠️ | `/v1/cache/metrics` returns hits/misses/hit_rate (`semantic_cache.py:159-170`) | Not shown in dashboard UI (no call in `frontend/src`); dashboard "cache hit rate" instead derives from traces that always say `False` (M7) — two metrics, one always 0 |
| No wrong answers | ⚠️ | Guards: exact model string, params signature (temperature/tools/tool_choice/response_format — not `max_tokens`), exact numeric-token tuple (`semantic_cache.py:53-60,119-125`); numeric-collision test (`test_phase3…:567-588`), response-format separation test (`:518-540`) | **Non-numeric entities unguarded**: "Summarize invoice for Asha" vs "…for Ravi" can cosine-collide above 0.85 and serve the wrong entity answer. Unbounded per-team entry growth (`:157` append, prune only on that team's access) |

### M5 Guardrails (brief §7-M5)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| PII phone/email/Aadhaar/PAN redacted before provider | ✅ | Patterns `guardrails_service.py:11-17` (PAN `[A-Za-z]` incl. lowercase, phone incl. `+91`/spaced `5-5`/`3-3-4`); applied in `_preflight_governance` both paths (`gateway_service.py:142-143`); tool-call args redacted (`guardrails_service.py:45-52`); before-provider + log-absence test (`test_phase3…:317-351`), stream test (`:473-497`) | Hindi/Devanagari PII: none (bonus, absent) |
| PII absent from logs | ✅ mostly | Request middleware logs method/path/status only (`main.py:67-73`); validation handler strips input (`main.py:108-124`, test `test_security_and_health.py:86-101`); provider-failure logs carry exception message only (`gateway_service.py:204`) | — |
| PII absent from traces | ❌ Partial→leak | Trace preview taken from **original** payload (`api/gateway.py:61,86,112`) and passed through a **second, weaker** redactor (`observability_service.py:18-35`): phone only `[6-9]\d{9}` form, PAN **uppercase only**, no spaced-phone, no `tomato_sk_` team-key pattern | Lowercase PAN, `98765 43210`-spaced phone, and this app's own `tomato_sk_…` keys survive into `redacted_prompt_preview` (truncated to 200 chars, `:35`). A grader sending lowercase PAN / spaced phone and checking traces/logs will find it. Fix: reuse `guardrails_service.redact_pii` + extend patterns; emit preview from sanitized request (§9) |
| Blocked topics per-team | ✅ | `check_blocked_topics` pre-redaction, substring case-insensitive on all message contents (`guardrails_service.py:56-67`); eval-team topics applied (C9); 403 tests (`test_phase3…:359-390`) | Tool-arg contents not scanned; dead duplicate `_check_blocked_topics` in gateway (`gateway_service.py:58-68`) never called (grep: definition only) — delete |
| JSON-schema validation + ONE repair | ⚠️ | Recursive validator type/enum/required/properties/items (`guardrails_service.py:95-128`); exactly one `MockProvider` repair call (`:192-205`), call-count test (`test_phase3…:412-438`); real-mode no-synthesis test (`:544-564`) | No `additionalProperties`/`pattern`/bounds checks. Mock-mode "repair" synthesizes schema-shaped content (`:208-216`) and returns it under the original response id/model — in mock grading this reads as success; walkthrough must disclose it. **Stream path never validates** (`gateway_service.py:253-299` has no `validate_or_repair_response` call) |

### M6 Prompt registry & evals (brief §7-M6)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Versioned prompts, active tracking, promote w/o deploy | ✅ | Create never flips active (`prompt_service.py:38-50`); promote flips sole active + stamps `promoted_at` UTC (`:53-94`); list exposes `active_version` (`:97-131`); registry test (`test_phase4.py:56-104`); UI create/promote+confirm modal (`App.tsx:779-885,1085-1102`) | Actor (`created_by`/`promoted_by`) is a **client-supplied string** (`schemas/prompt.py:13,17`, `api/prompts.py:49,89`); UI hardcodes `"console-user"` (`App.tsx:266,285`). "Who" is spoofable — derive from authenticated team/key instead |
| Prompt variables | ⚠️ | Stored per version (`prompt_service.py:42`); eval runner substitutes `{{input}}` only (`eval_runner_service.py:63`) | Gateway chat has no prompt/template reference (`schemas/chat.py:54-64`) — **no production render path**: promoted prompts change nothing at call time. A grader promoting v2 then chatting will see identical behaviour |
| Eval datasets stored | ✅ | CRUD team-scoped (`eval_runner_service.py:18-46`, `api/eval_runner.py:18-59`) | UI creates a fresh hardcoded dataset per run (`App.tsx:313-322`) and shows only latest run as raw JSON (`:921`) |
| Background jobs | ❌ | — | `POST /v1/evals/runs` runs synchronously in-request (`api/eval_runner.py:62-78` → `eval_runner_service.py:134-147` loops both configs inline). No `BackgroundTasks`, no queue/worker (grep clean). Brief §2.4/§7-M6 say "background evaluation jobs" — as built, a long eval blocks the request (and would time out under a grader with a big dataset) |
| v1 vs v2 × 2 models, accuracy/latency/cost | ⚠️ | Both configs evaluated, metrics persisted in `results_json` (`eval_runner_service.py:84-172`); key-presence test (`test_phase4.py:138-156`) | Accuracy = substring `expected in content.lower()` (`:75-77`) — with the UI's hardcoded dataset (`expected:"mock"`) it's tautologically ~1.0. Cross-config comparison is **version+model changed together** (A=v1+modelA, B=v2+modelB), so prompt vs model effects are confounded. Cost = flat ₹0.05/1k regardless of model (`:15,82`) |
| Real-mode refusal / quota untouched | ❌ **Broken** | Docstring claims mock-only (`eval_runner_service.py:106`) | No guard exists; `ProviderFactory.create_all()` (`:126`) returns **real** adapters in real mode and calls them directly, bypassing gateway quota reservation entirely (adapters check only mode+allow+key, `gemini.py:48-56`). Test expecting refusal 422 (`test_phase4.py:158-170`) statically fails (§8). In mock deployment this path is safe; the shipped code does not enforce it |

### M7 Observability (brief §7-M7)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Trace per request: route/provider/tokens/INR/latency/cache/fallback | ⚠️ | Schema carries all fields (`observability_service.py:38-54`, `models/trace.py:16-36`); non-stream success+failure emit (`api/gateway.py:72-113`); agent success emits (`refund_agent_service.py:76-90`) | Values fabricated: `provider` inferred from model-substring heuristic (`api/gateway.py:91-97`), `cost_inr/cache_hit/fallback_used` via `getattr(…,0.0/False)` on a response schema that has none of those fields (`schemas/chat.py:83-91`) so always defaults, `retry_count=0` hard-coded (`api/gateway.py:110`). Routing **policy** not in trace schema at all. Failure traces use `provider="gateway"`, zero tokens/cost (`api/gateway.py:78-82`) |
| Trace coverage matrix | ⚠️ | Success non-stream ✅; failure non-stream ✅ (error category); blocked/budget/RPM rejected ✅ (raised inside the route's try, `api/gateway.py:63-88`); cache-hit ⚠️ (emitted but `cache_hit=False`); chaos ⚠️ (emitted but `fallback_used=False`); **stream success/failure ❌ none** (route returns `StreamingResponse` at `api/gateway.py:39-60` with no emit; service records usage but no trace `gateway_service.py:253-299`); agent failure before gateway ❌ (order-not-found raises pre-emit `refund_agent_service.py:21`); auth 401 ❌ (dependency-stage, no team) | "Trace for every request" (brief §7-M7 first line) is false for streams — the exact traffic type graders favour for SSE tests |
| Async pipeline never blocks | ✅ | Bounded queue 1000 + drop-with-warning (`observability_service.py:57,99-102`); worker loop survives persist errors (`:128-136`); lifespan start/flush/stop (`main.py:29-35`); persistence without manual flush in running app (worker drains continuously; tests additionally call `flush_traces()` `test_phase4.py:196`) | Queue is module-global `asyncio.Queue` created at import (`:57`) — loop-binding fragility across test loops; worker is an **in-process task**, not a separate service (§5) |
| Dashboard p50/p95, error rate, spend by team (+ tokens, cache) | ⚠️ | Metrics math nearest-rank percentiles, team-scoped (`observability_service.py:169-219`, `api/observability.py:49-56`); UI cards p50/p95/error/cache/quota + provider bars (`App.tsx:669-723`) | Spend-by-team reads trace `estimated_cost_inr` which is always 0 from chat (above) → dashboard spend permanently ₹0 while `UsageRecord`s hold real estimates. UI renders spend as raw JSON `CodeBlock` (`App.tsx:714-722`). Metrics load **all** team traces into Python (`observability_service.py:184`) — unbounded |
| Tenant isolation traces/metrics | ✅ | Metrics+traces forced `team_id=team.id` (`api/observability.py:55,66`) | Cache-metrics endpoint is the exception (global counters, M4) |

### M8 Reference refund agent (brief §7-M8)

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Mock orders DB + tools `get_order/get_refund_policy/check_refund_eligibility/create_refund_request` | ✅ | All four (`refund_tools.py:10-129`); rules: perishable ≤2d spoiled/damaged/…, non-perishable ≤14d (`:25-43,46-93`); HTTP lookup (`api/refund_agent.py:112-129`) | `get_refund_policy` is never exposed as an LLM tool — agent flow is deterministic Python (`refund_agent_service.py:21-25`) + one summarization call, no tool-calling loop (`chat_req` has no `tools`, `:27-47`). Functionally complete; architecturally "workflow with an LLM narration step" — walkthrough must say so honestly |
| Seed data for demo team | ⚠️ | Seed endpoint per-team (`api/refund_agent.py:67-109`: ORD-100 perishable 1d ₹180, ORD-101 non-perishable 20d ₹450); UI Seed button (`App.tsx:1031-1033`) | **Migration drift (Blocker 6)**: on a migrations-built DB the second team to seed hits the global-PK `IntegrityError`. Fresh-team ORD-100 404 (live sim) resolves only after clicking Seed |
| Idempotency / ordering | ⚠️ | `create_refund_request` returns existing row for same order+team (`refund_tools.py:107-116`); resolve order: get→eligibility→gateway→create (`refund_agent_service.py:21-66`) | No unique constraint on `(order_id,team_id)` in `refund_requests` (model `models/refund.py:41-46` FK only) — concurrent duplicate resolves can double-insert. LLM call happens **before** persisting the refund decision (`:49-66`) — if gateway call fails, no refund row exists to retry from |
| Gateway-only LLM | ✅ | Only `GatewayService.chat_completion` import+call (`refund_agent_service.py:8,49`); grep: no provider SDK imports in agent path | No mock-lock: in real mode this burns lifetime quota (prior B3, still open §6) |
| Traces visible | ⚠️ | Success trace emitted with gateway model/tokens (`refund_agent_service.py:76-90`), visible via team traces/dashboard | `estimated_cost_inr`/`cache_hit`/`fallback_used` fabricated defaults (`:84-87`); `gateway_provider` inferred (`:68-75`) — live sim `gateway_provider:"mock"` |
| Representative cases e2e-tested | ⚠️ | Endpoint test ORD-100 spoiled→approved ₹180 (`test_phase4.py:239-276`); tool unit cases (`:208-235`) | No test for rejected path (ORD-101 expired), ineligible reason, cancelled order, or cross-team order access |

### G1–G3 + Bonus

| Item | Status | Evidence | Gap |
|---|---|---|---|
| G1 Admin UI: teams/keys/budgets/policies | ⚠️ Partial (keys only) | Keys tab: list/create-with-expiry/revoke via JWT (`App.tsx:930-1024`, `api/auth.py:151-220`); signup provisions team+key (`api/auth.py:50-80`) | **No team management, budget editing, or routing-policy UI or API at all** (grep `routing_policy` in `app/`: only model default + gateway read). Brief G1 lists all four; one of four exists |
| G2 Load test 50 concurrent streams, overhead p95 <50ms excl. provider, numbers in README | ❌ Missing numbers | Script exists, 50 default concurrency (`backend/scripts/load_test_streaming.py:28-48`) | No `__main__` (must import `run_load_test`), measures whole ASGI round-trip incl. mock provider with no overhead/provider split, **no recorded results anywhere** (no root README). Cannot claim the <50ms criterion |
| G3 Shadow traffic + comparison report | ❌ Missing | Grep `shadow` in `backend/app` + `frontend/src`: no feature (only CSS shadows) | Absent |
| Bonus: MCP server | ❌ Missing | Grep clean | Absent (cheapest bonus to add post-submit: one read tool over `get_dashboard_metrics`) |
| Bonus: A/B routing online | ❌ Missing | — | Eval-runner A/B is offline only (M6) |
| Bonus: Hindi PII | ❌ Missing | Patterns ASCII-only (`guardrails_service.py:11-17`) | Absent |
| Bonus/G1 note | — | — | The 3D topology hero (`GatewayTopology3D.tsx:63-293`, `three` dep `package.json:15`) is decoration, not admin functionality; effect re-creates the whole WebGL scene on every `busy` toggle (`:209` deps `[enabled, activePulse]`) — demo polish, some perf risk on low-end machines during walkthrough |

---

## 5. Deployment & submission hygiene

### 5.1 Architecture vs "multiple services" expectation

| Expected (brief §2) | Present today | Evidence |
|---|---|---|
| Gateway data plane (hot path) | ✅ logical module | FastAPI app, routers `main.py:145-155`; hot path = `api/gateway.py` → `services/gateway_service.py` |
| Control plane + admin UI | ⚠️ same app + SPA | Teams/keys/budgets/policies live as tables/endpoints in the **same** FastAPI process; UI is one Vite SPA (`frontend/src/App.tsx` 1107 lines, all tabs in one component) |
| Async trace pipeline gateway→queue→store | ⚠️ in-process | `asyncio.Queue` + lifespan task (`observability_service.py:57,139-143`, `main.py:32`). No separate worker module/entrypoint exists (`backend/scripts/` contains only the load test). Scaling the gateway/worker independently is impossible as deployed |
| Eval runner background jobs | ❌ synchronous endpoint | M6 row above |
| Reference agent via gateway only | ✅ | M8 row above |
| Suggested stack (Postgres/Redis/vector/ClickHouse/queue) | ⚠️ Postgres only | Persistent store = PostgreSQL via SQLAlchemy (`db/session.py:11-25`); cache/RPM/breakers/queue are in-memory dicts/queues — single-process by construction. "Any stack acceptable" (brief §3) covers this, but §2's multi-service diagram is aspirational vs the shipped topology; ARCHITECTURE.md must draw what exists |

### 5.2 Migrations-from-empty

- Chain is linear, single head: `fbcf0f26255e → 76704c0133ff → 974ce1b42630 → a02e6a1ad9d6 → 56bf736c9b39 → a5ced5b55722 → f170e24fd09b` (grep-verified `down_revision` links across `backend/alembic/versions/`).
- `56bf736c9b39` re-verified: **creates 7 tables** — `create_table` at lines 23, 36, 55, 69, 88, 113, 128 (`prompt_templates, prompt_versions, eval_datasets, eval_runs, trace_events, mock_orders, refund_requests`). No duplicate `token_budget`. The prior correction stands.
- **But** `mock_orders` PK/FK in that migration (`:124,138`) ≠ current model composite PK/FK (`models/refund.py:25-28,41-46`) and no subsequent revision reconciles them → from-empty deploys diverge from `create_all` dev/test DBs (Blocker 6). Also users migration (`a5ced5b55722:24-34`) matches `models/user.py:16-24` (minor: no `server_default` on `created_at`, no `team_id` index — ORM default covers inserts).
- **Executed-ness: never proven.** CI runs no `alembic upgrade head` step (`.github/workflows/ci.yml:51-55` = ruff + pytest only); the DB fixture uses `Base.metadata.create_all/drop_all` (`tests/test_phase4.py:22-24`); the one real-DB test (`test_security_and_health.py:240-285`) is **excluded in CI** (`ci.yml:55` `-k "not …"`) and itself uses the pre-existing schema via `AsyncSessionLocal`, not migrations. Whether the maintainer's local DB is at head is unverifiable here.
- **Fixture hazard:** `test_phase4.py:22-24` drops **all** tables on whatever `DATABASE_URL` `.env` points at — running the suite locally against the dev DB wipes dev data. CI uses an ephemeral PG service so it's safe there.

### 5.3 Deployment artefacts / live link / CORS / eval flag

- Docker/compose/Dockerfile/Procfile/Vercel/Render/Fly/Railway configs: **none in repo** (glob clean). Deploy docs are 3 lines (`docs/deployment/deployment-process.md:1-5`) + a stub page (`docs/releases/known-issues.md:3-4` even claims the frontend is "not yet implemented" — stale).
- Frontend build output path: `frontend/dist/` exists on disk (3 files: `index.html`, css, js — glob) and `build` script is `tsc && vite build` (`package.json:8`). No lint or test script exists (`package.json:6-10`).
- Env truth vs `.env.example` (`backend/.env.example:1-20`): **drift** — missing `JWT_SECRET` (`config.py:31`), `SEMANTIC_CACHE_THRESHOLD`, `SEMANTIC_CACHE_TTL_SECONDS` (`config.py:32-33`); ships `DEBUG=true` (`:3`) which enables SQLAlchemy echo (`db/session.py:13`) → bound parameters (emails, password hashes) in stdout logs if copied verbatim. Example otherwise matches (placeholders only: `YOUR_PASSWORD`, empty provider keys).
- CORS: hardcoded localhost origins (`main.py:47`) — a deployed separate-origin frontend will be blocked. Combined with relative-path frontend calls (§1 Blocker 2), the only zero-code-change deployment is **same-origin** (backend serves `dist` or a reverse proxy fronts both).
- `EVAL_ENDPOINTS_ENABLED`: must be `true` on the live deployment or the mandatory evaluator hooks 404 (`api/evaluation.py:22-23`). Trade-off to document: when on, **anyone** can mint unlimited teams/keys unauthenticated (`api/evaluation.py:31-40` has no auth dependency) — an abuse/DoS surface accepted by the brief's design; state it in README security notes and consider IP throttling post-submit. Live sim had it on (providers returned 200 unauthenticated).
- Staying up to 31 Jan: requires an always-on host (VM/containers), persistent Postgres, health-check restarts — explicitly **not** `vite dev` + `uvicorn --reload` on a laptop (`docs/development/setup.md:8`, `frontend/vite.config.ts:7`). §9 gives the concrete shape.

### 5.4 Repo / branch / secrets hygiene

- Remote: `https://github.com/praveen9392/tomato-ai-platform.git` (`.git/config:9`). Public status and creation-after-21-Dec are **unverifiable offline** (no network, shell denied) — say-so on the submission form and verify by eye on GitHub before submitting. First-commit date proxy command in §10.
- Default-branch contents: local `main` ≠ current feature branch commit (§1) — merge before submit; evaluators may clone the default branch.
- Worktree secret scan (grep patterns `sk-…{16,}`, `ghp_…`, `AKIA…`, `BEGIN…PRIVATE KEY`, `gsk_…`, `AIza…` over `backend/app`, `frontend/src`): **clean**. `password=` grep over `backend/app`: only parameter names (`core/security.py:25,32`, `api/auth.py:27,33`). Test/doc hits are obviously fake: `sk-1234…` prefix-masked fixture string (`tests/test_phase4.py:181,186`), brief's own `"tomato_sk_generated_key"` placeholder (`docs/Problem_statement.md:132`). No `tomato-dev-key` or real-looking `tomato_sk_…` in `frontend/src` (grep clean). `backend/.env` exists on disk, is gitignored (`.gitignore:8-10`), and was not read.
- **Git history secret scan: unverifiable this session** (shell denied) — exact timeboxed command for the user in §10. A single leaked key in history fails the brief even if today's tree is clean.
- Tracked junk: `frontend/dist/` and `frontend/node_modules/` are present on disk (glob; node_modules is large) and root `.gitignore:1-28` has **no** `node_modules/`, `dist/`, `.venv/` is listed (`:4`) but `.mypy_cache`/`.ruff_cache` are not. Prior audit observed `git status` M/D entries proving both trees tracked; **tracked status could not be re-verified this session** (shell denied) — run `git ls-files frontend/dist frontend/node_modules | Measure-Object` (§10) and `git rm -r --cached` if listed.
- `backend/test.py:1-24` — stray script calling the Gemini SDK (`google.genai`, not in `requirements.txt`) with `os.getenv`, `print()`, bypassing gateway+quota entirely. Delete before submit (if run, it would spend an unledgered real call; as shipped it likely just ImportErrors).
- `frontend/README.md:1-3` stale ("upcoming milestones"). Root README/ARCHITECTURE absent (§1). Scattered `docs/` are real but thin (`docs/architecture/system-overview.md:1-8`, `docs/architecture/database-design.md:1-10` predates users/prompt/eval/trace tables, `docs/development/setup.md:1-9` backend-only).

---

## 6. Security findings — new/changed vs prior full-audit + clean-code regressions from today's fixes

Prior baseline: `docs/reviews/code-review-2026-12-27-full-application-audit.md` (B1–B4, M-S1…, M-C1…). Only items **changed** by today's disk state are re-litigated here; unchanged carried items are listed once at the end.

### Prior-blocker re-verification (current disk)

| Prior ID | Verdict today | Evidence |
|---|---|---|
| B1 Seed steals foreign team's order | **⚠️ Partially fixed** | Logic fixed: seed checks `(team_id, order_id)` and never reassigns (`api/refund_agent.py:97-107`); composite PK in model (`models/refund.py:25-28`). **Not fixed for migration-built DBs**: migration still global PK (`56bf…:124`), no reconciling revision — second-team seed → `IntegrityError` 500 on deployed-from-empty DBs |
| B2 JWT secret falls back to `DATABASE_URL` | **⚠️ Partially fixed, new flaw** | Fallback gone: `JWT_SECRET: SecretStr` field (`config.py:31`), `_jwt_secret()` uses only it (`security.py:50-52`). New flaw: in-source default `dev-jwt-secret-change-me-in-production` (`config.py:31`), absent from `.env.example`, no production required/length validation. On a **public repo**, the default signing key is public knowledge → anyone can forge JWTs for a known `sub` UUID (blast radius still limited to JWT-gated routes `/me` + `/keys`, since resource routes use API keys; but the committed default must go) |
| B3 Refund agent can spend real quota | ❌ **Not fixed** | No mock-lock in `resolve_refund_case` (`refund_agent_service.py:49-55`); gateway reserve path applies in real mode (`gateway_service.py:99-112`). Mirror eval-style guard + test |
| B4 Sandbox-key button wrong path/proxy | **⚠️ Partially fixed by redesign** | Dead function still posts `/v1/eval/teams` with wrong fields (`App.tsx:170-191`) but is **never called** (grep: single match = definition). Live UI buttons now route logged-in users to the JWT Keys tab (`App.tsx:525-527,551-553,572-574` → `:930-968`) backed by real endpoints (`api/auth.py:174-202`), which works. Vite proxy still lacks `/api` (`vite.config.ts:9-10`) — only affects the dead function and any browser use of the eval hook in dev. Delete `createDemoTeam` or fix path+proxy+payload together |
| Trace metadata fabricated | ❌ Not fixed | M7 row (`api/gateway.py:91-110`) |
| Log-and-raise auth/team | ❌ Not fixed | `authentication.py:25-34`, `team_service.py:31-40` (RL-9 duplicate logging vs boundary handler `main.py:83-97`) |
| Repository untranslated (auth read) | ❌ Not fixed | `team_repository.py:17-26` no try (create path `:58-60` does translate ✅) |
| Provider parse unwrapped | ❌ Not fixed | `gemini.py:126-145`, `groq.py:119-137` (RL-9; also M-C1 from prior audit) |
| `frontend/dist`+`node_modules` tracked | ❓ Unverifiable | §5.4 commands |

### New / regressed findings (severity order, RL IDs from clean-production-python)

**[Blocker] RL-2/RL-10 — Real-call cap default regressed to 10.**
`backend/app/core/config.py:21`: `REAL_PROVIDER_CALL_LIMIT: int = Field(10, ge=0, le=10)`. Why it matters: `quota_service.py:29,43` seeds/clamps `max_attempts` from this setting; a deployment that merely doesn't set the env var (the code-default path) gets a 10-call lifetime cap — triple the brief's cap — and the guard test expecting rejection of `5` (`tests/test_security_and_health.py:28-32`) plus docs claiming `0..3` (`docs/development/configuration.md:6`) both contradict the code. Fix (one line, P0):
```python
REAL_PROVIDER_CALL_LIMIT: int = Field(3, ge=0, le=3)
```

**[Blocker] Plan §4 / RL-2-adjacent — Eval runner bypasses quota in real mode (regression vs prior "fixed" claim).**
`backend/app/services/eval_runner_service.py:126-147` builds `ProviderFactory.create_all()` and calls adapters directly; in real mode (`factory.py:27`) those are live Gemini/Groq with **no ledger reservation** (quota lives only in `GatewayService._invoke_provider`). Why: brief/plan forbid evals spending quota; here they can spend *unledgered* calls (worse than B3's ledgered spend). Fail-mode today: with allow-flag off, adapters 503 and the refusal test expecting 422 fails; with it on, real calls escape the cap entirely. Fix (P0): at `run_evaluation` entry, `if settings.LLM_MODE != "mock": raise ValidationError(...)` (422, matching the existing test) and always instantiate mock providers explicitly (`MockProvider(name="gemini", …)` ×2 as factory-mock does) regardless of mode.

**[Blocker] RL-2 — Publicly-known default JWT secret shipped in source.**
`config.py:31` default value (see B2 row). Fix (P0): `JWT_SECRET: SecretStr` required (no default), startup validator rejecting missing/known-dev values outside a test env, add `JWT_SECRET=` placeholder line to `.env.example`. Note dev tests constructing `Settings(DATABASE_URL=…)` (`test_security_and_health.py:19-32`) will then need the field supplied — update tests/default-test-env accordingly.

**[Major] — API-key expiry issued but never enforced.**
Keys created via `POST /v1/auth/keys` carry `expires_at` (`api/auth.py:182-189`, UI promises "automatic expiration" `App.tsx:934`) yet neither repository lookup (`team_repository.py:22` filters only `is_active`) nor the follow-up id query (`authentication.py:50`) checks it. Expired key = still-valid key. Fix: add `or_(APIKey.expires_at.is_(None), APIKey.expires_at > now)` in `get_active_team_by_key_hash`.

**[Major] RL-11/RL-9 — JWT claim parsing can 500.**
`security.py:86` `int(payload.get("exp", 0))` raises `ValueError` on non-numeric `exp` (outside the try at `:82-85`); `api/auth.py:110,144` `claims["sub"]`/`uuid.UUID(...)` raise `KeyError`/`ValueError` on signed-but-malformed claims → generic 500 instead of 401. Fix: validate claim types inside `decode_access_token`, return `None`; wrap `/me` parsing → `AuthenticationError`.

**[Major] — Signup races 500 (carried, still open).**
Team name derived from full name (`api/auth.py:58`) against globally-unique `teams.name` (`models/team.py:21`): second user with same display name (or concurrent duplicate email) → unhandled `IntegrityError` at `auth.py:72` commit → 500. Fix: suffix team names with short UUID; catch `IntegrityError` → rollback + `ValidationError`.

**[Major] RL-10/RL-2 — Stray real-call script outside the gateway.**
`backend/test.py:6-17` reads key from env directly and calls Gemini SDK. Delete the file before submitting (also removes a `print()`/scattered-env RL-3/RL-10 violation and a grader-grep magnet for "agent/provider SDK outside `app/providers/`").

**[Major] — Dead broken sandbox function remains callable-looking.**
`App.tsx:170-191` (`createDemoTeam`, wrong path/payload, uncalled). Either delete (preferred — Keys tab supersedes it) or fix to `/api/eval/team` + `{rpm,budget_inr,blocked_topics}` + add `/api` to `vite.config.ts:8-11` proxy. As-is it misleads the next reader and any grep-based grader.

**[Minor] RL-8 — Unbounded growth pockets:** cache entries per team uncapped (`semantic_cache.py:157`); RPM buckets never evicted (`governance_service.py:36-55`); dashboard loads all traces (`observability_service.py:184`); request payloads unbounded (`schemas/chat.py:58-64` no `max_length` on messages/content/tools; `max_tokens` no ceiling `:60`).

**[Minor] RL-7 — PBKDF2 (100k iters) synchronous in async auth handlers** (`security.py:28,37` via `api/auth.py:68,88`); no rate limit/dummy-verify on login, distinct email-exists signup error, 6-char password floor, bare-`str` email (`api/auth.py:25-33,54-56,88`) — carried M-S2/M-S3, unchanged. Also below current OWASP PBKDF2 guidance; embed iteration count in stored hash when raised.

**[Minor] — Dead code:** Mistral adapter never instantiated (`providers/mistral.py:24` vs `factory.py:27`), `models/lookup.py` unused, gateway `_check_blocked_topics` duplicate (`gateway_service.py:58-68`). Delete or wire deliberately.

**[Minor] Clean-code regressions from today's frontend work:** `App.tsx` is now a 1107-line single component (~30 `useState`s, all screens) — split by tab; stale-closure prompt bug persists (`loadPrompts` closes over `selectedPrompt` `App.tsx:237-248`, template buttons `setSelectedPrompt(…); void loadPrompts()` `:828-831` loads the *previous* prompt's versions); single global `busy` boolean races overlapping calls (`:47`); no fetch timeouts/aborts (`api.ts:10-35`); unencoded path params (`App.tsx:242,283,347,360`); clipboard `.catch` missing (`UI.tsx:43-47`); JWT+API key persisted in `localStorage` (`App.tsx:35-42,97-108`) with no logout revocation (sign-out clears state only `:143-148`, backend has no logout endpoint; JWT TTL 24h `security.py:11`). Positives retained: typed client (`types.ts` strict, no `any`), shared `apiFetch`, `aria-live` toasts, reduced-motion 3D fallback (`GatewayTopology3D.tsx:67-70`), no `dangerouslySetInnerHTML`/`console.*` (grep clean).

**Carried unchanged (from prior full audit, still open — not re-litigated):** bare SHA-256 API-key hashing without pepper (M-S1, `security.py:16`); governance silent skips when `db is None` (`governance_service.py:64-67,103-106`); `X-Request-ID` unbounded vs `String(64)` columns (`main.py:60`); raw `HTTPException` shapes in health/eval (`health.py:34-37`, `evaluation.py:23`); no security headers / docs exposure (`main.py:38-51`).

---

## 7. Walkthrough readiness (20-min AI walkthrough topics)

The brief's §11 headings expand to six questions the evaluators will probe. For each: can code+demo answer today?

| # | Topic | Answerable? | Where the answer lives / where you'd be embarrassed |
|---|---|---|---|
| 1 | Where does the hot path end? | ⚠️ Mostly | Route: auth dep → `_preflight_governance` (blocked→PII→budget→RPM) → cache lookup → routing candidates → `_invoke_provider` (breaker/chaos/quota/retry) → provider → validate/repair → `record_usage` **synchronously commits on the hot path** (`gateway_service.py:188-198`) → route emits trace via `put_nowait` and returns (`api/gateway.py:98-114`). Honest answer: "trace persistence is async; usage recording is not — that's the boundary I'd move first." If you claim "everything async", the code contradicts you |
| 2 | Circuit breaker open/close | ✅ with caveat | Closed→(3 failures)→open→(30s)→half-open→success closes / failure re-opens (`resilience.py:13-59`); demoable in mock via 3 chaos hits then a normal request (breaker test `test_security_and_health.py:144-159` proves cross-request persistence). Caveat to volunteer: per-process state, half-open admits unlimited probes, thresholds hard-coded not settings |
| 3 | Cache wrong-answer prevention | ⚠️ | Strong card: team-keyed + model-exact + params-signature + numeric-token-exact + threshold 0.85 + TTL prune (`semantic_cache.py:99-157`), tests for numeric collision & response-format. Embarrassment risk: non-numeric entity swap (names) has no guard beyond cosine; "embeddings" are lexical hashing — be ready to say why (offline/no-weights constraint) and what a real embedding model would change |
| 4 | Tenant isolation | ✅ | Team only from key hash (`authentication.py:48`), every service query carries `team_id` (prompts/evals/traces/refund spot-verified), cache dict keyed by team UUID, revoked-key + two-team tests (`test_security_and_health.py:163-186`). Caveats: global cache counters leak aggregates (M4); seed migration drift (Blocker 6) — if asked to demo two teams seeding ORD-100 on a fresh deploy, it 500s today |
| 5 | Quota enforcement (3-cap) | ⚠️ | Design story is strong: reserve-in-transaction `FOR UPDATE`, commit before send, chaos checked pre-reserve, failures consume, retries 0 real (`quota_service.py:37-63`). Embarrassment: cap default currently 10 in code (`config.py:21`) and eval/agent bypass paths — if you script the walkthrough saying "cap is 3, code-enforced", a grader reading `config.py:21` catches the mismatch. Fix default (P0, one line) then this becomes your best topic |
| 6 | First bottleneck at 10× | ⚠️ No data | Honest code-based answer: single-process everything — event loop doing PBKDF2 + lexical embeddings + per-request usage commit; in-memory RPM/cache/breaker per replica; trace queue drops past 1000; DB pool 10+20 (`db/session.py:14-15`); dashboard full-scan (`observability_service.py:184`). But there are **no recorded load numbers** (script has no `__main__`, no results doc) — "what breaks first" with zero measurements reads as speculation. Running the existing 50-concurrency script once and pasting results into README (P0/P1) converts this from liability to evidence |

Additional walkthrough traps worth pre-empting in README §"Known limitations" (all self-documented in `docs/releases/known-issues.md:3-4` but stale on frontend): buffered real-adapter streaming; mock-mode JSON synthesis in repair; trace field fabrication (say "spend/cache/fallback on traces are roadmap — usage records are authoritative" only after §9-P0 envelope fix, otherwise don't claim dashboard spend works).

---

## 8. Tooling evidence (exact)

**Executed in this session: none — shell was permission-denied** (`Permission denied: shell` on the opening `Get-Date`/git probe). Per audit rules, "not run" is stated rather than guessed. The main agent should re-run on the build machine, in mock mode only:

| Command | Result |
|---|---|
| `Get-Date -Format …; git status/log/remote` (repo root) | **Not run — permission denied.** Branch/remote above sourced from `.git/HEAD`, `.git/config` file reads instead |
| `cd backend && .\.venv\Scripts\pytest -q` | **Not run — shell denied.** Static prediction from code reads: `test_settings_validation_rejects_invalid_mode_and_unbounded_limit` (`tests/test_security_and_health.py:28-32`) fails vs `config.py:21` (`le=10` accepts 5); `test_eval_runner_comparison_and_refuses_real_mode` refusal half (`tests/test_phase4.py:158-170`) fails (503 from adapters, not 422; §6). 47 `def test_` functions exist across 6 files (health 2, gateway 4, security 10, providers 5, phase3 21, phase4 5 by grep) — treat the two predicted failures as must-verify, not as executed results |
| `ruff check app tests` (CI form, `ci.yml:52`) / `ruff check .` | **Not run — shell denied.** Config `pyproject.toml:6-13` (E,F,I,UP,B,SIM; line-length 100). Prior audit reported ruff failing on the new auth file — recheck required; `api/auth.py:1-220` as read shows no obvious unused imports, but only the tool decides |
| `mypy app` (config `pyproject.toml:15-17`) | **Not run — shell denied.** No CI mypy step (`ci.yml:51-55` has none) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **Not run — shell denied** |
| `npm run build` / lint (frontend) | **Not run — shell denied.** `build` = `tsc && vite build` (`package.json:8`); **no lint script exists** (`package.json:6-10`) |
| `alembic upgrade head` from empty DB | **Not run — shell denied.** No evidence it has ever been executed (§5.2); predicted to succeed structurally (linear chain) but produce the drifted `mock_orders` schema (Blocker 6) |
| Load test (`backend/scripts/load_test_streaming.py`) | **Not run.** Script lacks `__main__` (`:28-48` defines `run_load_test` only) |
| Secret-history scan `git log -p` | **Not run — shell denied** (§10 gives the command) |

CI as configured (`.github/workflows/ci.yml:1-55`): triggers push `main`+`feat/**` and PRs to `main` (`:3-7`); real PostgreSQL 16 service with health checks (`:17-29`); env pins `LLM_MODE=mock`, `ALLOW_REAL_PROVIDER_CALLS=false`, `EVAL_ENDPOINTS_ENABLED=true` (`:32-35`); steps = checkout → setup-python 3.12 → install → ruff → pytest **excluding** the real-repository test (`:55`, no `--strict`/fail-on-skip flag — pytest's default non-zero exit on failure is adequate; the gap is the excluded DB test). Missing: mypy, `audit.py`, frontend job, alembic-from-empty job. Note CI branches include `feat/**` so the current branch does run CI — but nothing merges it to `main` (Blocker 3).

Test-quality notes (static): several suites mock the DB/session cleverly (fake providers `test_gateway.py:26-91`, stub sessions) which keeps them fast/offline, but phase-4 tests hit the real dev DB via fixtures (drop_all hazard §5.2) and no test covers: auth signup/login/keys endpoints, key expiry, streaming tool calls, stream traces, adapter parse-failure path, refund rejected-path, or seed-after-migration. `test_llm_mode_is_mock` (`test_phase3…:446-447`) asserts the *local process env* is mock — environment-dependent, will fail wherever `.env` says otherwise.

---

## 9. Submission-day action list (deadline today 2026-12-27 23:59 IST)

Effort key: XS <15m · S 15–45m · M 1–2h · L 2–4h. Ordered smallest/safest first within P0.

### P0 — must do before submitting

1. **XS — Cap fix:** `config.py:21` → `Field(3, ge=0, le=3)`. Unblocks quota claims + settings test.
2. **XS — Delete `backend/test.py`** (stray unledgered real-call script, §6).
3. **XS — `.env.example`:** add `JWT_SECRET=` (placeholder), `SEMANTIC_CACHE_THRESHOLD=0.85`, `SEMANTIC_CACHE_TTL_SECONDS=300`; set `DEBUG=false`. (Pair with item 4.)
4. **S — JWT secret required:** remove code default (`config.py:31`), add startup validation (reject missing / the known dev string when `APP_ENV=production`); supply `JWT_SECRET` in CI env (`.github/workflows/ci.yml:31-35`) and test `Settings(...)` constructions. Generate the deployment secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"` — never commit it.
5. **S — Eval + agent mock-locks:** raise 422 when `LLM_MODE != "mock"` at `eval_runner_service.py:95` entry and `refund_agent_service.py:11` entry; make eval runner always use mock providers explicitly. Unblocks `test_phase4.py:158-170` and closes B3.
6. **S — Composite-PK migration:** new Alembic revision (down=`f170e24fd09b`) altering `mock_orders` PK to `(order_id, team_id)` and `refund_requests` FK to composite, matching `models/refund.py:25-28,41-46`. Verify: `alembic upgrade head` on a scratch empty DB, then seed as two teams.
7. **S — Frontend dead code:** delete `createDemoTeam` (`App.tsx:170-191`); add `"/api": "http://127.0.0.1:8000"` to `vite.config.ts:8-11` proxy. (Keys-tab flow already works for logged-in users.)
8. **S — Key-expiry enforcement:** expiry predicate in `team_repository.py:22` (§6). Or, if deferred, remove "automatic expiration" claims from `App.tsx:934` — don't ship UI copy the backend doesn't honour.
9. **M — Honest trace envelope (minimum viable):** have `GatewayService.chat_completion` return/attach `(provider, cost_inr, cache_hit, fallback_used, retry_count)` measured in the loop; route + agent emit from it instead of `getattr`/inference (`api/gateway.py:91-110`, `refund_agent_service.py:68-87`); emit a trace at stream end (success/error) from `stream_chat_completion`. Also switch trace preview to `guardrails_service.redact_pii` output (sanitized request) closing the M5 trace leak. This one change lifts Observability, M3-usage credibility, and dashboard spend simultaneously.
10. **M — Root `README.md`:** architecture summary + diagram link, setup (backend venv + `alembic upgrade head` + uvicorn; frontend `npm i`/`npm run dev`), full env table (incl. `JWT_SECRET`, `EVAL_ENDPOINTS_ENABLED=true` requirement + abuse trade-off, `LLM_MODE=mock`/`ALLOW_REAL_PROVIDER_CALLS=false` for the deployment), API/eval-hook examples (curl for auto, chaos, stream, tools), test-login flow (incognito → Sign Up → key auto-provisioned → Playground; returning users → Keys tab → Generate), feature-status table M1–M8 honest (use §4 statuses), load-test results (run item 13, paste numbers), quota design (reserve-before-send, cap 3), known limitations (buffered real streaming, lexical cache embeddings, in-process state), AI-usage/honesty note (AI coding tools used and reviewed — "understand every line" attestation). Create root `ARCHITECTURE.md` by consolidating `docs/architecture/*` + topology (hot-path boundary, breaker, cache guards, tenant isolation, quota flow, 10× bottleneck — §7 answers verbatim), data-model table list, trade-offs (single-process state, lexical embeddings, synchronous evals).
11. **M — Docs hygiene:** delete/rewrite stale lines: `frontend/README.md:3` → pointer to root README; `docs/releases/known-issues.md:4` frontend claim; `docs/development/configuration.md:6` already correct once item 1 lands.
12. **L — Deploy (see exact recipe below) + fix CORS/base-path as needed by the chosen topology.** Verify incognito from a phone/another network if possible.
13. **S — Run the load script once** (add a tiny `__main__` guard or inline `asyncio.run(run_load_test(key))` in a scratch snippet, mock mode, **not** committed key material): paste concurrency/success/p50/p95/throughput into README. Don't claim <50ms overhead unless measured as overhead (mock provider time ≈ 0 makes total≈overhead here — state that).
14. **S — Branch hygiene:** commit all today's fixes; merge `feat/phase-5-6-ui-e2e-verification` → `main` (or fast-forward main to it), push; confirm GitHub default branch = `main` and repo **Public**; confirm creation date > 21 Dec on GitHub UI.
15. **S — Git hygiene:** add `frontend/dist/`, `frontend/node_modules/`, `.mypy_cache/`, `.ruff_cache/`, `backend/.venv/` (already `:4`) to `.gitignore`; if tracked, `git rm -r --cached frontend/dist frontend/node_modules` + commit. Run history secret scan (§10) before pushing public.
16. **XS — Final verification curls against the live URL** (mock mode): `/health/live`, `/health/ready`, `GET /api/eval/providers` == `{"providers":["gemini","groq"]}`, create eval team → chat `auto` 200 → chaos `fail-provider=groq` still 200 → `stream:true` ends `[DONE]` → tools request returns `tool_calls` → seed refunds as that team → resolve ORD-100 approved → traces show the requests. Screenshot the dashboard for the submission text if a demo link field exists.

**Exact deployment recipe (single-origin, zero frontend code change):**
1. Provision PostgreSQL (managed free tier or Docker on the host): note the `postgresql+asyncpg://…` URL.
2. Backend host (any always-on container/VM; must stay up to 31 Jan — avoid laptop and sleeping free dynos): serve `uvicorn app.main:app --host 0.0.0.0 --port $PORT` from `backend/` with env: `DATABASE_URL=…`, `LLM_MODE=mock`, `ALLOW_REAL_PROVIDER_CALLS=false`, `REAL_PROVIDER_CALL_LIMIT=3`, `REAL_PROVIDER_RETRIES=0`, `EVAL_ENDPOINTS_ENABLED=true`, `JWT_SECRET=<generated>`, `SEMANTIC_CACHE_THRESHOLD=0.85`, `SEMANTIC_CACHE_TTL_SECONDS=300`, `DEBUG=false`, `APP_ENV=production`. Run `alembic upgrade head` **before** first boot. (No provider keys needed in mock mode.)
3. Frontend: `cd frontend && npm ci && npm run build` → serve `frontend/dist` **from the same origin** as the backend (preferred: small `StaticFiles` mount or any static server + reverse proxy sending `/v1`, `/health`, `/api` to uvicorn and `/` to `dist`). Do **not** deploy frontend and backend on separate origins without code changes: frontend uses relative fetches (`api.ts:24`) and CORS allows only localhost (`main.py:47`). If separate origins are unavoidable: make CORS origins env-driven + add a `VITE_API_BASE_URL` honored by `apiFetch` — budget M, not XS.
4. Evaluator seed flow (document in README): `POST /api/eval/team {"rpm":60,"budget_inr":5000,"blocked_topics":["politics"]}` → use returned key for all calls; or UI incognito sign-up for the visual path.

### P1 — should do (score recovery, post-submit or if time remains)

- Streaming tool-call deltas in `MockProvider` (and Groq stream pass-through) — Gateway +~2.
- OpenAI-nested error envelope `{error:{message,type,code}}` alongside existing fields — Gateway/Routing credibility with SDK graders.
- Per-policy distinct provider for `fastest` (adjust catalog metrics) + `routing_policy` field on eval-team payload + admin endpoint/UI for budgets/policies — Routing + G1.
- INR budget projection in `_preflight_governance` (estimate tokens × max rate) — Budgets +~2.
- Per-team cache metrics + dashboard cache-rate from cache counters; cap entries/team — Cache +~1.
- Background eval runs (`BackgroundTasks` + status polling) or honest rename to synchronous; confound-free eval design (v1/v2 on same model, then cross-model) — Prompt/evals +~2.
- Auth hardening batch: login rate-limit + dummy verify, password ≥12 with stored iteration count (`asyncio.to_thread` for PBKDF2), JWT library swap or claim-validation fix, key rotation endpoint (exists effectively via create+revoke — document), `sessionStorage` for API key.
- CI: add mypy + `audit.py` + frontend `tsc`/build + `alembic upgrade head` on empty PG + un-exclude the real-repository test (`ci.yml:55`); fix the two predicted test failures if items 1/5 slip.
- Fix stale-closure prompt bug (`App.tsx:237-248,828-831` pass name explicitly), split `App.tsx` by tab, per-action busy states, fetch timeouts, `encodeURIComponent` path params.
- Provider parse-wrap (`gemini.py:145`, `groq.py:137` → `ProviderError … from exc`) + fake-httpx adapter tests.

### P2 — after-submit polish

- Separate worker process for traces/evals; Redis-backed RPM/cache/breakers (multi-replica story); real embedding model for cache; gateway prompt rendering (active prompt → chat); shadow traffic (G3) comparison report; MCP read-only server ("which team spent most yesterday?" over `get_dashboard_metrics` — cheapest bonus points); Hindi PII patterns; A/B online routing; security headers + docs-off in production; dependency lockfiles/pins (`requirements.txt:1-16` all `>=`).

---

## 10. Appendix

### Files reviewed (this session, current disk)

Backend: `app/main.py`, `core/config.py`, `core/security.py`, `core/exceptions.py`, `db/session.py`, `api/{gateway,evaluation,auth,health,prompts,eval_runner,observability,refund_agent}.py`, `services/{gateway_service,routing_service,resilience,governance_service,semantic_cache,guardrails_service,quota_service,authentication,team_service,prompt_service,eval_runner_service,observability_service,refund_tools,refund_agent_service}.py`, `providers/{base,factory,mock,gemini,groq}.py` (+ mistral existence via grep), `schemas/{chat,evaluation,prompt,eval_runner}.py`, `models/{team,api_key,user,refund,trace}.py` (+ others via grep/migrations), `repositories/team_repository.py`, `alembic/versions/{56bf736c9b39,a5ced5b55722,…}` (chain via grep), `pyproject.toml`, `requirements.txt`, `.env.example`, `scripts/load_test_streaming.py`, `test.py`.
Frontend: `src/App.tsx` (full), `src/api.ts`, `src/types.ts`, `src/components/{UI,GatewayTopology3D}.tsx`, `vite.config.ts`, `package.json`, `README.md`.
Repo/docs: `.gitignore`, `.git/HEAD`, `.git/config`, branch refs, `.github/workflows/ci.yml`, `docs/Problem_statement.md`, `docs/architecture/{system-overview,database-design}.md`, `docs/development/{setup,configuration}.md`, `docs/deployment/deployment-process.md`, `docs/releases/known-issues.md`, `docs/index.md`, prior audit `docs/reviews/code-review-2026-12-27-full-application-audit.md`, tests `test_{health,gateway,providers_resilience,security_and_health,phase3_governance_cache_guardrails,phase4}.py` (phase3 read in large part).
Not read (by instruction): `backend/.env` (any values). Not executed: everything in §8.

### Unverifiable items + exact commands for the user

1. GitHub public status / creation date / default branch → check in browser; CLI proxy: `git log --reverse --format="%ad %h %s" --date=iso | Select-Object -First 3` (oldest commit should be ≥ 2026-12-21 — note repo creation ≠ first commit; GitHub UI "Created …" is authoritative).
2. Tracked junk: `git ls-files frontend/dist frontend/node_modules backend/.venv | Measure-Object -Line` (any output >0 = tracked).
3. Secret history (timeboxed): `git log --all -p -G "(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[A-Z0-9]{12,}|BEGIN [A-Z ]*PRIVATE KEY|tomato_sk_[A-Za-z0-9_-]{16,})" --format="COMMIT %h" | Select-String "COMMIT|tomato_sk_|sk-|ghp_|AKIA|PRIVATE" | Select-Object -First 50` — inspect hits masked; a hit in history requires rewrite (e.g. `git filter-repo`) + force-push **before** the repo is relied on as public-clean.
4. Branch ancestry `main` vs feature: `git log --oneline main..feat/phase-5-6-ui-e2e-verification | Measure-Object -Line` and reverse.
5. Tool execution + migrations-from-empty + load numbers: commands in §8, run in `backend/` mock mode.
6. Live deployment URL / uptime to 31 Jan: none exists in repo to verify (§5.3).

### Method note on live evidence

Parent-session browser-sim claims (health 200s, `/api/eval/providers` == `["gemini","groq"]`, fresh-key chat 200 mock groq with usage, observability trace provider `"mock"`, prompt create/promote 200, eval smoke 200, fresh-team ORD-100 404, validation 422 strips input) are **consistent** with the code paths cited above (e.g. trace provider `"mock"` matches the substring-inference fallback at `api/gateway.py:91-97` for non-gemini/llama model names; ORD-100 404 matches team-scoped `get_order` `refund_tools.py:10-22` before seeding). They were treated as claims to re-verify in code, per instructions — not re-executed here.

### Addendum

> Last updated: 2026-12-27 (+05:30, date-level — shell permission-denied; no `Get-Date` available). Report written to `docs/reviews/code-review-2026-12-27-problem-statement-compliance.md` as the session's only write. If P0 items 1–9 land, re-run §8 commands and append a dated addendum here rather than editing findings above.

---
