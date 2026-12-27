# Tomato AI Platform — Requirement-Wise Re-Audit (Problem Statement M1–M8 / G1–G3 / Bonus)

> Last updated: 2026-12-27 (+05:30, date-level — `Get-Date` was shell-permission-denied in this session)

> Spec: `docs/Problem_statement.md` (M1–M8 mandatory, G1–G3 good-to-have, bonus MCP/A-B/Hindi, exact test hooks §5, scoring §10, walkthrough §11, submission §12–13). Baselines re-read: compliance, compliance-rereview, mandatory-M1–M8 simulation (16:11 IST), simulation-rereview (16:17 IST), full-application audit — all in `docs/reviews/`. **Every claim below was re-verified against current disk; prior reports' live claims are cited as prior-pass claims, never copied as this audit's executions.**
> Branch (file-read, shell denied): `.git/HEAD:1` = `feat/phase-5-6-ui-e2e-verification`; refs unchanged from prior scans (feature `6a0bff0…`, `main` `6d3ecd3…`) — i.e. today's fixes are **uncommitted** working-tree state. Remote `https://github.com/praveen9392/tomato-ai-platform.git` (`.git/config:9`).

## 0. Live-mode determination (safety gate for this audit)

**Result: live process mode NOT verifiable in this session; NO provider-calling probes were executed.**

- Shell probe (`Get-Date`, process list, `.env` mtime) → `Permission denied: shell`. Process `CreationDate` vs `.env` `LastWriteTime` comparison therefore **could not be performed**.
- Non-secret switch values only, read by targeted grep of `backend/.env` (secret lines never read/printed): `DEBUG=true` (`backend/.env:3`), `LLM_MODE=mock` (`:6`), `ALLOW_REAL_PROVIDER_CALLS=false` (`:7`), `REAL_PROVIDER_CALL_LIMIT=10` (`:8`), `EVAL_ENDPOINTS_ENABLED=true` (`:16`). `JWT_SECRET` presence count: **not checked** — the available grep tool prints whole lines, which would expose a value; shell denied removes the safe count-only route (user command in §8-appx).
- **Startup-trap consequence (static reasoning, labelled as such):** `config.py:21` now bounds the limit `le=3` while `.env:8` sets `10`; settings load that file (`config.py:42-46`) and instantiate at import (`:49-55`) → a fresh local process/pytest import **should fail pydantic validation** until the local value is `3`. A currently-running process, if any, must predate the `le=3` edit (loaded old code). Prior simulation passes reported real-mode processes (16:11: quota 9/10 at cap 10; 16:17: fresh DB 0/3) — those are prior-pass claims in `…-mandatory-m1-m8-simulation*.md:7,10`, **not** re-verified here.
- Verdict applied throughout: live rows = **Not live-tested**; code verdicts stand on file evidence + existing tests (static). Any probe of this audit's is code-read only.

**Settings-instantiation check (pure pydantic, no DB/provider): not executed** (shell denied) — the trap above is static reasoning from `config.py:21,42-46,55` × `.env:8`, labelled accordingly everywhere it is cited. CI is unaffected (`.github/workflows/ci.yml:31-35` sets no limit → code default 3).

---

## 1. Executive verdict + revised score

### Verdict: **NOT READY to submit yet — close, with one operational trap and uncommitted fixes**

Since the compliance-rereview (61/100), the following are **verified fixed on current disk**: cap ceiling `le=3` (`config.py:21`); eval mock-lock restored + strict 422 test restored (`eval_runner_service.py:106-109`, `test_phase4.py:170`); refund-agent mock-lock added (`refund_agent_service.py:23-26`); composite-PK migration **filled** with real constraint ops (`8d0ed184a0cf:19-44` — no longer a stub); trace redaction unified onto guardrails `redact_pii` first (`observability_service.py:15,33`); trace cost fallback (flat ₹0.05/1k) so spend is no longer identically zero (`api/gateway.py:98-100`); `backend/test.py` **deleted** (glob clean); `.gitignore` now ignores `frontend/dist/` + `frontend/node_modules/` (`:5-6`); render.yaml env corrected to mock/false/3/eval-true (`render.yaml:13-20`).

Still blocking a confident submit: **(a)** local `.env` limit=10 vs new `le=3` → local startup/pytest trap (Render unaffected; one-line local fix, §7-P0-1); **(b)** nothing is committed/merged (refs unchanged) — GitHub submission would not contain today's fixes; **(c)** JWT known-default retained in code (`config.py:31` — Render `generateValue` mitigates that host only; local `.env` presence unverifiable here); **(d)** README still 41 lines with no env table/load numbers/test-login flow/AI log (§4); **(e)** no live deployment evidenced in-repo (Vercel rewrites target `tomato-ai-backend.onrender.com`, `vercel.json:5,9,13` — a target, not proof).

### Revised score estimate (vs 61/100 baseline; conditional on correct mock deployment)

| Area | Pts | Δ vs 61-baseline | One-line reason |
|---|---:|---|---|
| Gateway (15) | **10** | = | Shape/SSE/tools unchanged; stream-tools + flat errors remain |
| Routing & Resilience (15) | **11** | = | cheapest≡fastest; chaos real-mode caveat unchanged |
| Budgets & Limits (10) | **6** | = | Token projected, INR not; stream usage fabricated |
| Semantic Cache (8) | **5** | = | Lexical embeddings, global counters, uncapped |
| Guardrails (12) | **9** | +1 | Trace previews now pass strong `redact_pii` first (`observability_service.py:33`) |
| Prompt Registry & Evals (12) | **7** | +1 | Mock-lock + strict test restored; but single `MockProvider` serves both "models" (`eval_runner_service.py:129`) |
| Observability (10) | **6** | +1 | Cost fallback makes spend non-zero; provider/cache/fallback still heuristic/default |
| Reference Agent (8) | **6** | +1 | Mock-lock added; composite migration filled |
| Engineering (10) | **6** | +1 | Cap/render/test.py/gitignore fixed; local trap + uncommitted + thin docs hold it down |
| **Core total** | **66/100** | **+5** | Range ≈62–70, conditional on mock deployment with limit=3 |
| Bonus (+30) | **0** | = | MCP/shadow/Hindi/A-B-online all absent (grep clean) |

If the run configuration is real-mode (as prior-pass live processes were) or localhost-only at grading time, expect the contract-heavy areas to collapse far below these numbers (chaos must-succeed fails in real mode; mandatory features count only live, `Problem_statement.md:500`).

---

## 2. MASTER TABLE (primary deliverable — requirement | status | evidence | gap)

Status: **Pass** = works in code (+test/live where noted) · **Partial** = exists but incomplete/wrong · **Fail** = missing/broken · **Not live-tested** = code-verified only this pass (shell denied; prior-pass live claims cited separately).

### Contract hooks (§5 of brief, exact)

| # | Requirement | Status | Evidence (file:line / test / live-prior) | Gap / next action |
|---|---|---|---|---|
| K1 | `POST /v1/chat/completions` non-stream OpenAI shape (`id/object/created/model/choices.message/usage/finish_reason`) | Pass | `schemas/chat.py:75-91`; mock fills `providers/mock.py:81-101`; prior live sim 200s (16:11 report) | Error bodies flat `{error,detail,request_id}` (`main.py:98-105`), not OpenAI-nested — status-code graders pass, strict SDK parsers may not |
| K2 | `stream:true` SSE chunks + `[DONE]` | Partial | Mock chunks + DONE `mock.py:114-138`; route `api/gateway.py:48-60`; prior live stream 200 `[DONE]` (16:11) | Real adapters buffer-then-emit one chunk (`gemini.py:197-231`, `groq.py:139-171`); no `stream_options`/usage chunk in schema (`chat.py:54-64`) |
| K3 | Tools param (non-stream) | Partial | Mock first-tool only `mock.py:63-77`; Gemini parse `gemini.py:159-169`, Groq `groq.py:73-83`; prior live Groq tool-call ✅ (16:11) | Parse runs outside adapter try (`gemini.py:145`, `groq.py:137`) — garbage 200 → raw 500, no fallback, quota stuck `reserved`. **Streaming tools: mock ignores `tools` (`mock.py:103-138`), Groq stream drops them** |
| K4 | `Authorization: Bearer`; missing/malformed/invalid/revoked→401 | Partial | `authentication.py:43-52`; 401 class `exceptions.py:18`; tests `test_gateway.py:142-149`, `test_security_and_health.py:45-58`; prior live 401s ✅ | Case-sensitive `"Bearer "`; **expired keys accepted** — `team_repository.py:22` checks `is_active` only, `expires_at` never compared (grep: only written `api/auth.py:182-189`) |
| K5 | Chaos `fail-provider=<name>` → still succeeds via fallback | Partial (mock Pass / real Fail) | Parse `routing_service.py:69-78`; force-fail pre-quota `gateway_service.py:92-97,228-235`; prior live: mock-design fallback ✅, **real-mode chaos-groq 503** (16:11 M2) | Real-mode re-raise (`gateway_service.py:205-206,230-234`) contradicts brief §4.2 whenever a grader hits a real-mode deployment. Deployment must be mock (render.yaml now is ✅ `render.yaml:13-16`) |
| K6 | Chaos names == `GET /api/eval/providers` exactly | Pass | `api/evaluation.py:43-48` → `routing_service.py:33-35` factory keys = `["gemini","groq"]` (`factory.py:14-27`); exact test `test_gateway.py:162-164`; prior live 200 ✅ | Unknown name → 403 (`gateway_service.py:73-75`) — defensible, undocumented. `mistral` catalogued (`routing_service.py:20`) but not a provider → 403 |
| K7 | `POST /api/eval/team {rpm,budget_inr,blocked_topics?}` → `{api_key}`, fields applied | Pass (when flag on) | Route/schema `api/evaluation.py:31-40`, `schemas/evaluation.py:4-15`; stored `team_service.py:22-29`→`team_repository.py:40-45`; blocked enforced (`guardrails_service.py:56-67`, prior live 403 ✅); rpm from team (`gateway_service.py:146-148`); `budget_inr` stored+checked `governance_service.py:83-87` | Flag must be on: local `.env:16=true` ✅ (file), render ✅ `render.yaml:19-20`, `.env.example:19=false` (copying example → 404). No `routing_policy`/`token_budget` field — graders cannot set them |
| K8 | Any unknown model (incl. `"auto"`) → team policy; explicit known respected | Partial | `routing_service.py:43-66` (any unsupported → policy sort); prior live unknown-model 200 ✅ (16:11) | **cheapest≡fastest≡groq** with catalog (`:18-19`); only best_quality differs. No API/UI to set an eval team's policy. Response `model` = candidate default (sane) |
| K9 | Repo public, created after 21 Dec | Not live-tested | Remote `praveen9392/tomato-ai-platform` (`.git/config:9`); migration create-dates 2026-12-24/27 in-tree | Public status + creation date unverifiable offline/shell-denied — user verifies on GitHub + `git log --reverse` oldest commit (§8) |
| K10 | Tool/endpoint names exact for agent | Pass | `get_order`/`get_refund_policy`/`check_refund_eligibility`/`create_refund_request` `refund_tools.py:10,25,46,96`; routes `/v1/agents/refund/*` `api/refund_agent.py:16,46,67,112` | `get_refund_policy` is an internal function only (no HTTP/LLM-tool exposure) |

### M1 Gateway

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M1.1 | Chat completions, OpenAI-compatible | Pass | K1 | Flat error envelope (K1) |
| M1.2 | SSE streaming | Partial | K2 | Buffered real adapters; stream-tool gap |
| M1.3 | Tool calling | Partial | K3 | Parse-wrap + streaming deltas |
| M1.4 | ≥2 real providers behind one API | Partial | Gemini+Groq adapters gated mock≠real (`gemini.py:48-56`, `groq.py:43-51`); Groq default now `openai/gpt-oss-120b` (`groq.py:26`, prior live ✅). Gemini default still `gemini-2.0-flash` (`gemini.py:28`) + fictional `gemini-4-hydrogen` (`:33`) — prior pass: explicit gemini id 404 upstream | Retired ids remain selectable → 404s with no real-mode fallback. Verify/remove ids |
| M1.5 | Per-team API keys, hash-only | Partial | `security.py:19-22` generation, hash-only store `models/api_key.py:27`, team-from-key `authentication.py:48` | Bare SHA-256 no pepper (`security.py:16`); revoked ✅, **expired not enforced** (K4) |

### M2 Routing & resilience

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M2.1 | Policies cheapest/fastest/best_quality | Partial | `routing_service.py:17-66` | cheapest≡fastest outcome (K8) |
| M2.2 | Fallback 429/5xx/timeout/connection | Pass (mock) | Mock modes `mock.py:36-44`; adapter mapping (504/status/502); loop `gateway_service.py:175-206`; prior live explicit-404s terminal in real mode | Non-`ProviderError` parse failures don't fall back (K3) |
| M2.3 | Retry + exponential backoff | Partial | `resilience.py:62-82` jittered; gateway 1 retry mock / 0 real (`gateway_service.py:115-118`) | Base delay 0.01s — nominal backoff |
| M2.4 | Circuit breaker lifecycle (app-scoped) | Partial | Threshold 3 / recovery 30s hard-coded (`resilience.py:18-19`); half-open logic `:39-46`; breakers on app-state singleton (`api/gateway.py:18-24`); cross-request test `test_security_and_health.py:144-159` | Per-process only; half-open admits unlimited probes (`resilience.py:46`); not settings-tunable |
| M2.5 | Chaos-on must succeed | Partial | K5 (mock ✅ / real ❌ prior live) | Deployment-gated (render now mock ✅) |

### M3 Budgets & limits

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M3.1 | Per-team token budget | Pass | Projected pre-check `governance_service.py:77-81` both paths via `_preflight_governance` | Not settable via eval hook (K7). Estimate = word count |
| M3.2 | Per-team INR budget | Partial | Stored/checked `governance_service.py:83-87`; prior live budget=0 team created (breach not probed, quota protection) | **No projection** — only past spend checked; crossing request always admitted; at mock rates graders need ~10³–10⁴ requests to trip ₹5000 |
| M3.3 | Per-key RPM | Pass | Key id plumbed `authentication.py:49-51` → limiter `gateway_service.py:146-148`; team rpm value; endpoint 429 test `test_phase3…:127-148` | In-memory per-process; buckets never evicted |
| M3.4 | Clear 429s | Pass | `RateLimitOrBudgetError` 429 `exceptions.py:30-36` | Flat envelope (K1) |
| M3.5 | Usage == provider tokens | Partial | Non-stream records provider usage verbatim (`gateway_service.py:188-198`); prior live **exact match 858 tokens** (16:11 M3) ✅; mock labelled `is_simulated` (`governance_service.py:108,121`) | Stream usage = words + chunk-count (`gateway_service.py:275-289`); cache hits record no usage; mock tokens themselves fabricated (`mock.py:79-80`); concurrency overshoot possible (check-then-act) |

### M4 Semantic cache

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M4.1 | Embedding-based matching | Partial | 128-d L2 vectors + cosine `semantic_cache.py:17-45` | **Lexical** hashing (tokens+trigrams `:24-35`), not a semantic model — paraphrase misses, identity hits |
| M4.2 | Configurable threshold + TTL | Pass | `config.py:32-33` bounded [0,1]/≥1, defaults 0.85/300 | Absent from `.env.example` (§4). Not API-runtime-configurable |
| M4.3 | Per-team isolation | Pass | Entries keyed by team UUID `semantic_cache.py:89,157`; isolation test `test_phase3…:227-265` | Hit/miss **counters global** (`:90-91`) — metrics leak aggregates; endpoint ignores team (`api/gateway.py:120-127`) |
| M4.4 | Hit-rate metric exposed | Partial | API `/v1/cache/metrics` hits/misses/rate (`semantic_cache.py:159-170`); prior live counters moved ✅ | Dashboard shows trace-derived rate (cache_hit always False, M7) — **two different metrics, UI one always 0**; cache API not rendered in UI |
| M4.5 | No wrong answers | Partial | Guards: model-exact + params-signature + numeric-tuple (`:53-60,119-125`); tests numeric/format separation | Non-numeric entity swaps unguarded beyond cosine; entries **uncapped** append (`:157`); params sig omits `max_tokens` |

### M5 Guardrails

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M5.1 | PII (phone/email/Aadhaar/PAN) before provider | Pass | Patterns incl. lowercase PAN + spaced/intl phone `guardrails_service.py:11-17`; applied both paths `gateway_service.py:142-143`; tool-args `:45-52`; tests incl. stream (`test_phase3…:317-351,473-497`) | Hindi/Devanagari: none (bonus) |
| M5.2 | PII absent from logs | Pass | Middleware logs path/status only `main.py:67-73`; validation strips input `main.py:108-124` | — |
| M5.3 | PII absent from traces | Pass (improved) | `redact_sensitive_text` now runs `redact_pii` **first** (`observability_service.py:15,33`) then secret patterns; previews pass through it (`:98`) — lowercase PAN/spaced phone now covered by guardrails patterns | Residual: `tomato_sk_…` team keys not matched by `sk-` pattern (`:21`) nor `redact_pii`; preview still taken from original payload (`api/gateway.py:61`) — mitigation is the stronger redactor, not source hygiene |
| M5.4 | Blocked topics per-team (incl. eval-hook teams) | Pass | `guardrails_service.py:56-67` pre-redaction both paths; eval values stored (K7); prior live 403 pre-provider, quota untouched ✅ (16:11/16:17) | Tool-arg text not scanned; dead duplicate `_check_blocked_topics` (`gateway_service.py:58-68`) |
| M5.5 | JSON-schema validation + exactly one repair | Partial | Recursive validator `guardrails_service.py:95-128`; one mock repair `:192-205` (call-count test); mock-synthesis guard `LLM_MODE=="mock"` intact (`:208-216`); real-mode 422 test ✅ | No additionalProperties/pattern/bounds; **stream path never validates**; mock synthesis returns fabricated content under original response id/model (disclose) |

### M6 Prompts & evals

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M6.1 | Versioned prompts, active tracking, promote w/o deploy | Pass | `prompt_service.py:11-94`; prior live create×2 inactive → promote active ✅ (16:11/16:17) | — |
| M6.2 | Prompt variables + render path | Partial | Variables stored `prompt_service.py:42`; eval substitutes `{{input}}` only (`eval_runner_service.py:63` in `_evaluate_config`) | **Gateway never renders prompts** — no prompt field in chat schema (`chat.py:54-64`); promoting v2 changes no chat behaviour |
| M6.3 | Actor (who/when) from AUTH | Fail | `promoted_at` server UTC ✅ `prompt_service.py:91`; but `created_by`/`promoted_by` are client strings (`api/prompts.py:49,89`, prior live `"e2e-sim"`/`"recheck"` verbatim) | Derive actor from authenticated key/team; UI hardcodes `"console-user"` |
| M6.4 | Datasets stored | Pass | `eval_runner_service.py:18-46`; prior live dataset create 201 ✅ | UI creates hardcoded dataset per run, shows latest run as raw JSON |
| M6.5 | v1-vs-v2 × 2 models: accuracy/latency/cost asserted | Partial | Metrics computed+persisted (`eval_runner_service.py:49-92,145-168`); test asserts keys+mode (`test_phase4.py:151-156`) | **Both configs now run on one `MockProvider()` (`:129`)** — model dimension is a string label; substring accuracy (`:75-77`); cost flat ₹0.05/1k; version+model confounded in one comparison |
| M6.6 | Background jobs | Fail | — | Synchronous in-request (`api/eval_runner.py:62-78`); no queue/task (grep clean) |
| M6.7 | Real-mode refusal + quota untouched | Pass (restored) | Guard `eval_runner_service.py:106-109` (422 `ValidationError`) **before** dataset load; strict test `test_phase4.py:158-170` asserts 422 ✅; explicit `MockProvider` (`:129`) — no factory/real path | Test not executed this session (shell denied) — static pass |

### M7 Observability

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M7.1 | Trace per request — success (non-stream) | Partial | Emit `api/gateway.py:101-116`; prior live traces ✅ | Provider **inferred** from model substrings (`:91-97`), not plumbed; cost = flat fallback ₹0.05/1k (`:98-100`) |
| M7.2 | Trace — failure / blocked / budget / chaos | Partial | Error emit `api/gateway.py:72-88` (incl. preflight rejections, which raise inside the try); prior live blocked trace persisted async ✅ (16:17) | Error traces hardcode `provider:"gateway"`, tokens/cost 0 — pollutes provider distribution |
| M7.3 | Trace — stream / cache-hit / agent | Fail (stream) / Partial | **Stream: no emit anywhere** (route returns `StreamingResponse` `api/gateway.py:39-60`; grep `emit_trace` in `gateway_service.py`: none). Cache-hit: emitted but `cache_hit=False` (`getattr` `:111`). Agent success emit `refund_agent_service.py:82-96` | "Trace for every request" false for streams (brief's favoured traffic). Agent failure pre-gateway: no trace |
| M7.4 | Fields real vs fabricated | Partial | Latency measured ✅; tokens provider-real (non-stream) ✅; cost now flat-fallback `api/gateway.py:98-100` (non-zero, inaccurate); `cache_hit/fallback_used` always False via `getattr` (`:111-112`), `retry_count=0` hard-coded (`:113`); no routing-policy field in trace schema | Envelope plumbing still required (§7) |
| M7.5 | Async pipeline (queue→worker→store, never blocks) | Pass | Bounded queue 1000 drop-warn `observability_service.py:58,100-103`; worker survives errors; lifespan `main.py:29-35`; prior live async persistence w/ lag ✅ | In-process task (not a separate service); module-global queue |
| M7.6 | Dashboard p50/p95/error/spend-by-team (+tokens/cache/quota) | Partial | Metrics math team-scoped `observability_service.py:177-219`; UI cards `App.tsx:669-723` | **Spend & Tokens card is raw JSON CodeBlock** (`App.tsx:715-721`); provider bars from polluted trace field; quota card uses DB `max_attempts` only (`observability_service.py:206`) diverging from enforcement `min(db,settings)` (`quota_service.py:43`) on legacy cap-10 ledgers |
| M7.7 | Tenant isolation (traces/metrics) | Pass | Forced `team_id=team.id` `api/observability.py:55,66` | Cache-metrics global (M4.3) |

### M8 Reference agent

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| M8.1 | Mock orders DB + 4 tools, deterministic rules | Pass | `refund_tools.py:10-129` (perishable ≤2d / non-perishable ≤14d, reason lists); prior live seed/get/404 ✅ | Tools are Python functions; no LLM tool-calling loop (chat has no `tools` `refund_agent_service.py:33-53`) — workflow+narrate, disclose |
| M8.2 | Seed works for fresh team (composite PK) | Partial | Seed logic team-scoped `api/refund_agent.py:97-107`; model composite `models/refund.py:25-28`; **migration filled** `8d0ed184a0cf:19-44` (drop/recreate PK+FK) | Execution unverified (no alembic run this session; assumes PG default constraint names `mock_orders_pkey`/`refund_requests_order_id_fkey`); second-team-from-empty seed test absent. Prior live seed ✅ was on `create_all` DB |
| M8.3 | Idempotency | Partial | Existing-row return `refund_tools.py:107-116` | No unique constraint `(order_id,team_id)` on `refund_requests` — concurrent resolves can duplicate |
| M8.4 | Ordering | Partial | get→eligibility→gateway→create `refund_agent_service.py:27-72` | LLM call precedes persisting decision; gateway failure leaves no refund row |
| M8.5 | Gateway-only LLM | Pass | Only `GatewayService` import/call (`refund_agent_service.py:10,55`); grep: no provider SDK in agent path | — |
| M8.6 | Mock-lock (cannot spend quota) | Pass (added) | Guard `refund_agent_service.py:23-26` before tools/gateway; model still `"auto"` (`:34`) but mode-gated to mock factory providers | No dedicated test for agent refusal found (grep tests: eval refusal only) — add one |
| M8.7 | Traces visible | Partial | Success emit `:82-96`, team-scoped list/dashboard | Provider inferred (`:74-81`), cost/cache/fallback `getattr` defaults (`:90-93`) |
| M8.8 | Representative cases tested | Partial | Approved-case endpoint test `test_phase4.py:239-276`; tool units `:208-235` | Rejected/expired/cancelled/cross-team cases untested |

### G1–G3 + Bonus

| # | Requirement | Status | Evidence | Gap |
|---|---|---|---|---|
| G1 | Admin UI: teams/keys/budgets/policies | Partial | Keys tab full CRUD via JWT (`App.tsx:930-1024`, `api/auth.py:151-220`); signup provisioning ✅ prior live | **No teams/budgets/policies screens or APIs** (grep `routing_policy` in `app/`: model+read only). 1 of 4 areas |
| G2 | Load: 50 concurrent streams, overhead p95 <50ms excl. provider, in README | Fail (numbers) | Script exists (`backend/scripts/load_test_streaming.py:1-48`, default 50) | No `__main__`; measures total ASGI incl. mock (no overhead split); **no results in README** (grep clean); not run this session |
| G3 | Shadow traffic + comparison report | Fail | Grep `shadow` in `backend/app`: none | Absent |
| B1 | Bonus MCP server | Fail | Grep `mcp` in `backend/app`: none | Absent (cheapest bonus: read tool over dashboard metrics) |
| B2 | Bonus A/B routing online | Fail | Eval A/B is offline only (M6) | Absent |
| B3 | Bonus Hindi PII | Fail | Patterns ASCII-only (`guardrails_service.py:11-17`); grep Devanagari: none | Absent |

---

## 3. Detailed findings (delta since rereview, severity order)

**[Blocker] Local startup trap — `.env` limit 10 vs code `le=3`.** `backend/.env:8` (`REAL_PROVIDER_CALL_LIMIT=10`, non-secret switch read) × `config.py:21,42-46,55`. *Scenario:* fresh local restart or `pytest` collection imports `app.core.config` → pydantic `ValidationError` → nothing starts locally; a still-running old process keeps serving old code with a stale ledger. *Why it matters:* deadline-day demo/CI confusion; graders running locally hit a dead app. *Fix (user runs, values are non-secret):* set local `REAL_PROVIDER_CALL_LIMIT=3`, restart; verify `python -c "from app.core.config import settings; print(settings.LLM_MODE, settings.REAL_PROVIDER_CALL_LIMIT)"` prints `mock 3` — **before** any probe. (Static-reasoned, not executed here.)

**[Major] Migration `8d0ed184a0cf` filled but execution-unverified.** `8d0ed184a0cf:21-30` drops `refund_requests_order_id_fkey` + `mock_orders_pkey` by assumed PG auto-names. *Scenario:* if names differ (e.g. DB created via `create_all` or older Alembic), `upgrade head` fails on Render boot (`render.yaml:7` chains alembic && uvicorn → deploy fails entirely, fail-closed but dead). *Fix:* run `alembic upgrade head` once on a scratch empty DB + two-team seed curl; adjust names/`postgresql` introspection if needed. Also: if a deployed DB already stamped the old empty-stub revision, a retro-filled body won't re-run — add a successor revision there.

**[Major] Eval "2-model" comparison degraded to 1 mock provider.** `eval_runner_service.py:129` single `MockProvider()` for both configs; `_evaluate_config` labels results with the requested model strings. *Scenario:* grader compares config_a/b metrics — identical provider behaviour, accuracy differences only from prompt text. Safety (mock-lock) is correct; evidentiary value is thin. *Fix (P1):* two named mocks (`MockProvider(name="gemini", default_model=…, supported_models=…)` × groq, mirroring `factory.py:15-26`) + pick by model.

**[Major] Key expiry still issued-but-unenforced; README advertises it.** `team_repository.py:22` vs `README.md:6`. *Fix:* expiry predicate (one line) + test — or remove claim today.

**[Minor] Trace quota divergence.** Dashboard `real_calls_max = DB max_attempts` (`observability_service.py:206`) vs enforcement `min(db, settings)` (`quota_service.py:43`): on any legacy cap-10 ledger the UI shows `/10` while enforcement stops at 3. *Fix:* dashboard `min()` too.

**[Minor] `createDemoTeam` dead code persists** (`App.tsx:170-173`, wrong path `/v1/eval/teams`, uncalled) — delete (XS).

**Carried unchanged (one-line group, reference compliance §6):** flat error envelope; case-sensitive Bearer; streaming tools absent (mock/Groq); adapter parse unwrapped (`gemini.py:145`, `groq.py:137`); cheapest≡fastest; INR unprojected; stream usage fabricated; lexical cache + global counters + uncapped entries; prompt actor spoofable + no render path; sync evals; trace provider inference + cache/fallback `getattr` + stream traces absent + error provider `"gateway"`; spend raw-JSON UI card; G1 missing budgets/policies; G2/G3/bonus absent; log-and-raise (`authentication.py:25-34`); repository read untranslated; PBKDF2 sync-in-async; JWT claim-parse 500 paths (`security.py:86`); dead Mistral/lookup/`_check_blocked_topics`.

**Positive deltas credited:** cap ceiling, both mock-locks + strict tests restored, unified trace redaction, cost fallback, filled migration, `backend/test.py` deleted, gitignore dist/node, render.yaml env corrected, Groq default `gpt-oss-120b`.

---

## 4. Deployment & submission checklist

| Item | Present? | Evidence | Fix |
|---|---|---|---|
| render.yaml build/start/rootDir | ✅ | `render.yaml:5-7` (`rootDir: backend`, pip install, `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`) — correct cwd/module | — (alembic-failure = deploy failure is fail-closed; verify migration first) |
| render env (non-secret values) | ✅ fixed | `mock/false/"3"/eval "true"` (`:13-20`); `JWT_SECRET generateValue` (`:11-12`, no plaintext ✅); `DATABASE_URL sync:false` manual (`:9-10`) | Provider keys (`:21-24`, `sync:false`) unnecessary in mock — remove or leave blank |
| Health check | ❌ missing | No `healthCheckPath` in render.yaml; endpoint exists (`api/health.py:23-31`) | Add `healthCheckPath: /health/ready` |
| DATABASE_URL asyncpg form | ⚠️ manual | Engine built direct from string (`db/session.py:11-13`); Neon URL must be `postgresql+asyncpg://` (README:39 shows form) | Convert at provisioning |
| Frontend same-origin | ✅ design | Vercel rewrites `/v1`,`/api`,`/health` → onrender host (`vercel.json:2-15`); host matches service name (`render.yaml:3`) — verify actual hostname post-deploy; CORS localhost-only (`main.py:47`) bypassed by server-side rewrites | If Render assigns a different hostname, edit `vercel.json:5,9,13` |
| Free-tier sleep to 31 Jan | ⚠️ risk | No `plan:` in render.yaml → free instance sleeps idle; first-hit cold start through Vercel rewrites may timeout | Paid plan or accept+document; warm-up ping |
| Live URL claimed in repo | ❌ | README:38-41 names stack only; no URL anywhere (grep) | Deploy, then add URLs to README |
| README setup/env/logins/status/AI-log/load | ❌ (§2-K-docs in rereview carried) | `README.md:1-41` unchanged: no env table (grep JWT/EVAL/SEMANTIC: none), no test-login flow, no load numbers, no AI log; setup omits `.env` copy step (`:21` alembic would fail w/o `DATABASE_URL`) | §7-P0-4 content pass |
| ARCHITECTURE diagram/data-model/trade-offs/walkthrough | ⚠️ thin | ASCII diagram ✅ (`ARCHITECTURE.md:4-17`), tables listed (`:15`), 4 trade-off bullets (`:19-23`) — composite claim now backed by filled migration code (execution unverified) | Add columns/FKs, walkthrough answers (§5), in-memory limits |
| `.env.example` accuracy vs `config.py` fields | ⚠️ drift | Missing `JWT_SECRET`, `SEMANTIC_CACHE_THRESHOLD/TTL` (fields `config.py:31-33`); `DEBUG=true` (`:3`) vs code default False + SQL echo (`db/session.py:13`); values otherwise placeholders ✅ | XS append + DEBUG=false |
| Secrets worktree | ✅ clean (grep) | `sk-/ghp_/AKIA/PRIVATE KEY` patterns in `backend/app`: no matches (this pass); render.yaml no secret values | History scan still owed (§8) |
| Tracked dist/node_modules | ❓ unverifiable | `.gitignore:5-6` now ignores both ✅ (on-disk fix); `dist/` still on disk untracked-or-not unknown (shell denied); staged deletions per main-agent claim **not independently verified** | `git ls-files frontend/dist frontend/node_modules` (user) |
| Branch → main merge | ❌ | Refs unchanged (`main 6d3ecd3 ≠ feat 6a0bff0`); all today's fixes uncommitted | Commit → merge → push → verify default branch (§7) |
| Repo public / created >21 Dec | ❓ unverifiable | Remote known; status/date need GitHub UI | User verifies |

## 5. Walkthrough readiness (6 topics)

| Topic | Answerable from code/docs? | Evidence | Gap |
|---|---|---|---|
| Hot-path boundary | ⚠️ Code yes, docs no | `_preflight`→cache→route→provider→validate→sync `record_usage` commit (`gateway_service.py:188-198`)→async `put_nowait` trace (`api/gateway.py:101-116`); ARCH mentions queue only (`ARCHITECTURE.md:16,21`) | State the boundary honestly: traces async, usage sync — first thing to move at scale |
| Circuit breaker open/close | ✅ code | `resilience.py:18-46` (3 fails → open; 30s → half-open; success closes) + cross-request test | Volunteer caveats: per-process, hard-coded, unlimited half-open probes |
| Cache wrong-answer prevention | ⚠️ | Numeric+params+model guards, threshold/TTL (`semantic_cache.py:53-60,99-157`) | Non-numeric entities; lexical-not-semantic embeddings — pre-empt both |
| Tenant isolation | ✅ code | Team-from-key (`authentication.py:48`), `team_id` on all service queries, cache keyed by team, two-team tests | Global cache counters; composite-PK migration execution unverified |
| Quota ledger flow | ✅ code | Reserve/FOR UPDATE/commit-before-send (`quota_service.py:37-63`), chaos pre-reserve, failures consume, real retries 0; cap now `le=3` code + render env 3 | Local `.env` trap (§3) + dashboard `min()` divergence (M7.6) — fix/mention |
| 10× first bottleneck | ⚠️ opinion only | Code facts: in-process RPM/cache/breaker, pool 10/20 (`db/session.py:14-15`), queue 1000 drop, dashboard full-scan, sync PBKDF2/usage-commit | **No measured load evidence** (script unrun, no numbers) — run it (mock) and paste into README |

## 6. Tooling evidence (exact)

**Executed this session: nothing** — opening shell probe (Get-Date/process/.env-mtime/git) → `Permission denied: shell`. Per-command:

| Command | Result |
|---|---|
| `Get-Date`, `git status/log/ls-files`, process CreationDate, `.env` mtime | Not run — shell denied (refs/config read from files instead) |
| Settings instantiation vs local `.env` (pure pydantic) | Not executed — shell denied; trap statically reasoned (§0, §3) |
| `pytest -q` (venv) | Not run — shell denied. Static: CI-form should now pass settings-cap (`config.py:21` le=3 × test value 5 `test_security_and_health.py:31`) and eval-refusal (`test_phase4.py:170` strict 422 vs guard `eval_runner_service.py:106-109`); **local** run should fail at collection until `.env` limit→3 (§3). 47 tests by grep (unchanged inventory) |
| `ruff check app tests`, `mypy app`, skill `audit.py` | Not run — shell denied. CI has ruff only (`ci.yml:51-55`), no mypy/audit/frontend/alembic steps (unchanged) |
| `npm run build` / lint | Not run — shell denied; build script exists (`package.json:8`), no lint script |
| Load test run | Not run — shell denied + script has no `__main__` (`load_test_streaming.py:28-48`) |
| Live API probes | **None executed** — live mode unverifiable (§0); prior-pass live results cited as prior claims only |

## 7. P0 before submit (XS first) vs P1/P2

**P0:**
1. **XS — Local `.env`:** `REAL_PROVIDER_CALL_LIMIT=3` (un-traps local startup/pytest); restart; confirm settings print `mock 3` before any probe. (User-side edit; this audit does not write `.env`.)
2. **XS — Commit everything + merge to `main` + push** (refs still at compliance-scan hashes; GitHub must contain today's fixes). Verify Public + created-after-21-Dec + default branch on GitHub UI. Run history secret scan (§8) before relying on public-clean.
3. **XS — `.env.example`:** append `JWT_SECRET=`, `SEMANTIC_CACHE_THRESHOLD/TTL`; `DEBUG=false`. Delete dead `createDemoTeam` (`App.tsx:170-173`).
4. **S — Verify migration execution:** `alembic upgrade head` on scratch empty DB (constraint names in `8d0ed184a0cf:21-22`); two-team seed test (A seeds ORD-100, B seeds own ORD-100, A still resolves its row). If Neon already stamped the stub-era revision, successor revision instead.
5. **S — README/ARCH content pass:** env table vs `config.py` fields; deployment values; incognito test-login flow (signup→auto-key; returning→Keys tab — and fix blind spots: login returns no key `api/auth.py:91-95`); load numbers (run script mock-mode via scratch wrapper); AI-usage log; honest M-status incl. expiry caveat until enforced; walkthrough answers (§5).
6. **S — Key-expiry enforcement** (`team_repository.py:22` predicate + test) or remove README/UI expiry claims (`README.md:6`).
7. **S — Deploy & verify:** Neon (`+asyncpg` URL) → Render blueprint (healthCheckPath add) → Vercel (hostname check vs `vercel.json`) → curl checklist (§8); decide sleep/plan; add live URLs to README. **Re-run venv pytest/ruff/mypy + `npm run build` on your machine** and paste results.
8. **M — Trace envelope** (provider/cost/cache/fallback/retries from `GatewayService`; stream traces; error-provider ≠ `"gateway"`; dashboard quota `min()`).

**P1:** streaming tool deltas (mock/Groq); OpenAI error envelope; adapter parse-wrap; distinct fastest catalog + policy setter API/UI; INR projection; per-team cache metrics + dashboard wiring + entry caps; two named mock providers in evals + background eval jobs; auth hardening (login throttle, dummy-verify, PBKDF2 `to_thread`+iterations, JWT claim validation, production JWT-required); CI (+mypy/audit/frontend/alembic-from-empty, un-exclude real-DB test); test-DB isolation (stop `drop_all` on dev DB, `test_phase4.py:22-24`); dashboard charts instead of raw JSON spend.
**P2:** separate trace/eval workers; Redis state; real embeddings; gateway prompt rendering (actor from auth); G3 shadow; MCP bonus; Hindi PII; A/B online; retire dead model ids + Mistral/lookup dead code; dependency lockfiles.

## 8. Appendix

**Files reviewed:** baselines (5 prior reports, simulation pair skimmed in full head/sections), `docs/Problem_statement.md` (cap grep), `README.md`, `ARCHITECTURE.md`, `render.yaml`, `frontend/vercel.json`, `.gitignore`, `.github/workflows/ci.yml`, `backend/.env.example`, non-secret `.env` switches only (grep, §0), `app/core/{config,security}.py`, `app/api/gateway.py`, `app/services/{eval_runner_service,refund_agent_service,routing_service,observability_service(head),resilience,governance_service,guardrails_service,quota_service,semantic_cache,refund_tools}.py` (grep/read scoped), `app/providers/{groq,gemini}.py` (grep), `app/repositories/team_repository.py`, `alembic/versions/8d0ed184a0cf…`, `backend/scripts/load_test_streaming.py` (head), tests (phase4/security scoped + 47-inventory grep), `frontend/src/App.tsx` (grep-scoped), `.git/HEAD`+refs+config. Not read: any secret value anywhere.

**Unverifiable (shell denied / offline) + exact user commands:**
- Live mode/process: `Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Select ProcessId,CreationDate,CommandLine`; compare vs `(Get-Item backend/.env).LastWriteTime`; JWT presence count only: `(Select-String -Path backend/.env -Pattern '^JWT_SECRET=.+').Count`
- Git state: `git status --short; git log --oneline main..HEAD; git ls-files frontend/dist frontend/node_modules backend/.env`
- Secret history: `git log --all -p -G "(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[A-Z0-9]{12,}|BEGIN [A-Z ]*PRIVATE KEY|tomato_sk_[A-Za-z0-9_-]{16,})" --format="COMMIT %h" | Select-String "COMMIT|tomato_sk_|sk-|ghp_|AKIA|PRIVATE" | Select-Object -First 50`
- Tooling: `cd backend; .\.venv\Scripts\pytest -q; .\.venv\Scripts\ruff check app tests; .\.venv\Scripts\mypy app; python -c "from app.core.config import settings; print(settings.LLM_MODE, settings.REAL_PROVIDER_CALL_LIMIT)"` (after P0-1; expect `mock 3`, no provider/DB calls); `cd frontend; npm run build`
- Public/creation/default-branch + live URLs: GitHub UI + curls (`/health/ready`, `/api/eval/providers`, eval-team→auto chat→chaos-groq→stream→tools→seed→resolve→traces) on the deployed hosts. **No provider-calling probe until settings print `mock 3`.**

### Addendum

> Last updated: 2026-12-27 (+05:30, date-level — shell permission-denied; no `Get-Date`/process/mtime access, no live probes executed). Requirement audit written to `docs/reviews/code-review-2026-12-27-requirement-audit.md`. Headline deltas vs 61-point rereview: cap `le=3`, both mock-locks + strict tests, filled composite migration, unified trace redaction, cost fallback, deleted stray script, gitignore dist/node, corrected render env — **66/100 conditional on mock deployment**. Blocking remnants: local `.env` limit=10 startup trap vs new `le=3`, all fixes still uncommitted/unmerged, JWT code-default, thin README, no evidenced live URL. Fix `.env`→3 first, commit/merge, then deploy-verify.
