# Mandatory M1–M8 Live Simulation Results — Tomato AI Platform

> Last updated: 2026-12-27 16:11:11 +05:30 (IST)

**Targets:** frontend `http://127.0.0.1:5173/` · backend `http://127.0.0.1:8000/` (same-origin via Vite proxy)
**Method:** browser-driven UI simulation (new redesigned frontend: signup gate, Home/3D topology, Playground, API Keys, Observability, Prompt Registry, Evaluation Runner, Refund Agent) + same-origin API probes executed in the page, per mandatory item M1–M8 of the problem statement.
**Mode discovered live:** ⚠️ backend is currently running in **real-provider mode** (real Groq model responses), global real-call quota **9 used / 1 remaining (cap 10)**. Provider-calling probes were **stopped after M1/M2** to protect the remaining quota; everything below marked *not executed live — quota protection* was verified by code/unit evidence from prior passes instead. Do not run further chat calls against this process until it is restarted with `LLM_MODE=mock`.

---

## Executive summary

| # | Requirement | Live verdict | One-line evidence |
|---|---|---|---|
| M1 | Gateway: streaming SSE + tool calls ≥2 providers, per-team keys | ⚠️ Partial (real mode) | SSE ✅, tools ✅ (real Groq), auto/explicit routing executed; explicit Gemini/Groq legacy model names 404; auth 401s correct |
| M2 | Routing cheapest/fastest/best-quality; fallback 429/5xx/timeout; retries+backoff+breaker; chaos-on must succeed | ❌ Fail (real mode) / ⚠️ Partial (mock design) | Chaos `fail-provider=groq` → **503 no fallback** in real mode; chaos `gemini` on groq-routed auto → 200. Breaker/retry not live-provable without burning quota |
| M3 | Per-team token + ₹ budgets, per-key RPM, clear 429s; usage matches provider tokens | ⚠️ Partial | Usage accounting ✅ exact (858 tokens = sum of provider-reported). Live budget/RPM breach tests **not executed** (would spend last real call); token budget not settable via eval-team API |
| M4 | Semantic cache: embeddings, threshold+TTL configurable, per-team isolated, hit-rate metric | ⚠️ Partial | Metrics live: hits 0 / misses 7 / entries 5. Repeat-prompt hit test not executed (quota). Lexical hashing, not real embeddings |
| M5 | PII redaction (phone/email/Aadhaar/PAN) pre-provider + logs; blocked topics; JSON-schema + 1 repair | ⚠️ Partial | Blocked-topic live ✅ 403 pre-provider, quota unchanged. PII/schema live chats skipped (quota) — prior mock/unit evidence passes; trace-preview redaction still narrower (lowercase PAN) |
| M6 | Prompt registry + evals v1-vs-v2 × 2 models (accuracy/latency/cost), promote w/o deploy | ⚠️ Partial | Prompt v1/v2 create + promote ✅ live. Eval dataset create ✅; eval **run not executed** (real-mode runner would call real providers — see Findings). No render/substitution path |
| M7 | Trace per request (route/provider/tokens/₹/latency/cache/fallback); dashboard p50/p95, error rate, spend by team | ⚠️ Partial | Traces ✅ incl failures now; p50/p95 real (472/712 ms); **spend ₹0 despite 858 tokens**, error traces provider=`gateway`, streams emit **no trace**, UI spend card is raw JSON |
| M8 | Refund agent tools on mock DB via gateway, traces visible | ⚠️ Partial | Seed ✅ (`ORD-100/101`), get-order ✅, missing-order 404 ✅. Resolve **not executed live** (would spend last real call; agent has no mock-lock). No agent trace verified |

**Score-relevant headline:** the gateway core demonstrably works against real Groq today, but the deployment configuration contradicts the brief's test expectations (chaos must succeed; evals must be mock-only) and the quota is nearly exhausted at cap **10**, not 3.

---

## M1 — Gateway

| Probe (live, Team-A eval key unless noted) | Result |
|---|---|
| `POST /v1/chat/completions` `model:"auto"` | **200** — `model:"openai/gpt-oss-120b"`, `finish_reason:"stop"`, usage `{prompt:73, completion:85, total:158}` |
| Unknown model `"totally-unknown-xyz"` | **200** — routed by policy to same Groq model (auto-equivalent) ✅ (contract: any unknown name routes by team policy) |
| Explicit `mock-fast` / `mock-strong` (real mode) | **200** — both silently route to `openai/gpt-oss-120b` (alias → policy default; response model ≠ requested alias) |
| Explicit `gemini-2.0-flash` | **404** `provider_error "Gemini returned HTTP 404"` — model id retired/invalid upstream; no fallback (real mode) |
| Explicit `llama-3.1-8b-instant` | **404** `provider_error "Groq returned HTTP 404"` — model decommissioned upstream |
| Tools (`get_weather`, “weather in Paris?”) | **200** — `finish_reason:"tool_calls"`, `tool_calls[0].function.arguments = {"city":"Paris"}` ✅ |
| Streaming `stream:true` | **200** `text/event-stream`, 3 SSE events, `[DONE]` present, assembled text fragmented char-wise (`h\ne\nl\nl\no…` artifact — see Findings) |
| No Authorization header | **401** `authentication_error "Missing or malformed Authorization header"` ✅ |
| Invalid key | **401** `authentication_error "Invalid or inactive API key"` ✅ |
| Malformed body (`messages` as string w/ marker secret) | **422** `ValidationError`, detail `[{loc,msg,type}]` — **submitted input not echoed** ✅ |

Per-team keys: three eval teams created live via `POST /api/eval/team` (main `rpm=60,budget_inr=5000,blocked_topics=["bannedword"]`; budget team `budget_inr=0`; RPM team `rpm=2`) — all 200, 42-char `tomato_sk_…` keys. Signup flow (below) also provisions a key per workspace.

**Gaps:** ≥2-provider claim rests on Gemini adapter existing (Gemini live call 404'd on model name, not auth — key present/working transport); streaming tool-call deltas not probed live (provider stream drops `tool_calls` per prior code review); explicit-model aliasing (`mock-fast` → default model in response) is confusing.

## M2 — Routing & resilience

| Probe | Result |
|---|---|
| `GET /api/eval/providers` | **200** `{"providers":["gemini","groq"]}` — matches chaos-accepted names ✅ |
| Chaos `fail-provider=gemini`, `model:"auto"` (policy→groq) | **200** via Groq ✅ (gemini wasn't selected, so this doesn't prove fallback) |
| Chaos `fail-provider=groq`, `model:"auto"` | **503** `provider_error "Chaos simulated failure for provider 'groq'"` — **no fallback, request fails** ❌ vs brief “with chaos header on, requests must still succeed” (real-mode no-real-fallback design; in mock mode fallback exists per earlier unit/e2e passes) |
| Chaos `fail-provider=nope` | **403** `policy_violation` (semantic 400 expected; minor) |
| Explicit 404 providers (above) | terminal `provider_error` 404, no fallback in real mode |
| Circuit breaker / retries / backoff | **Not live-provable safely** — would require repeated failing real calls (quota at 1 remaining). Code path: breaker now app-scoped (`app.state`), retry narrow `ProviderError` + jitter, real-mode retries 0. Chaos-groq failure recorded a breaker failure (17 ms short-circuit on the chaos error itself) but subsequent Groq auto call still succeeded — breaker open state not externally observable this run |
| Policies cheapest/fastest/best_quality | Auto routed to Groq `openai/gpt-oss-120b` in all probes; distinct policy outcomes **not demonstrable live** (eval-team creation has no `routing_policy` field; catalog is static, cheapest≡fastest winner in prior reviews) |

## M3 — Budgets & rate limits

| Check | Result |
|---|---|
| Usage accounting vs provider tokens | ✅ **Exact**: sum of the 6 successful non-stream usages = **858 total tokens** = `token_usage_by_team` in metrics |
| INR budget (team `budget_inr=0`) | **Not executed live** — used-only check admits first request, which would spend the last real call; prior unit/mock evidence: check exists, INR estimate missing (crossing request admitted, next rejected) |
| Token budget | **Not settable via required hook** — `EvalTeamCreateRequest` schema has only `rpm`, `budget_inr`, `blocked_topics`; token budget is a DB/model field only. Graders cannot set it via `/api/eval/team` |
| Per-key RPM (`rpm=2` team created) | **Not executed live** (needs 2 successful real calls). Prior passes: limiter per-key wiring fixed in code (`api_key_id` via auth state), unit + endpoint tests passed in mock suites |
| 429 shapes | Budget/RPM 429 handler exists (prior passes); not triggered live this run. Blocked-topic 403 (M5) proves pre-provider rejection path consumes **no quota** (quota stayed 9/10) ✅ |

## M4 — Semantic cache

| Check | Result |
|---|---|
| Live cache metrics after M1/M2 probes | `{"hits":0,"misses":7,"total_lookups":7,"hit_rate":0,"entries_count":5}` |
| Repeat-prompt hit | **Not executed live** (quota). Earlier mock-mode session: misses incremented correctly |
| Team isolation | Counters are **global**, not per-team — isolation is by entry partitioning in code (prior unit test: Team B misses on Team A's entry ✅); metrics endpoint cannot prove isolation per team |
| Wrong-answer guards | Params signature + numeric-tuple guard present (prior passes); non-numeric near-duplicates untested; entries unbounded (no cap/eviction) |
| Embeddings | Lexical feature-hashing + cosine (deterministic), not a semantic embedding model — similarity ≈ token overlap |
| Config | Threshold/TTL are env settings (`SEMANTIC_CACHE_*`, bounded) — not runtime-configurable via API |

## M5 — Guardrails

| Check | Result |
|---|---|
| Blocked topic (Team A `blocked_topics:["bannedword"]`) | ✅ **403** `policy_violation "Request blocked by team policy: 'bannedword'"`, pre-provider, quota unchanged (9/10), error trace emitted |
| PII pre-provider (phone/email/Aadhaar/PAN) | **Not executed live** — sending PII probes would spend the last real call. Prior mock/unit evidence: all 4 patterns redacted before provider incl. `+91 98765 43210` and lowercase PAN, tool-args redacted, logs clean |
| PII in traces/logs | Trace previews use a **separate narrower** redactor (uppercase-only PAN, India-mobile-only phone) — lowercase PAN / intl formats can survive into `redacted_prompt_preview` |
| JSON-schema + 1 repair | **Not executed live** (quota). Prior mock evidence: validator recursive (nested/type/enum), exactly one mock-only repair, real-mode raises 422 without disguising synthetic content ✅ |

## M6 — Prompt registry & evals

| Check | Result |
|---|---|
| Create prompt v1 (`refund-summary-md`, `variables:["input"]`) | **201**, `is_active:false` ✅ |
| Create v2 (new version must not change active) | **201**, `is_active:false`, list still `active_version:null` ✅ |
| Promote v2 | **200**, `is_active:true`, `promoted_by:"e2e-sim"` (client-supplied string accepted as-is), list `active_version:2` ✅ no deploy |
| Variable substitution/render | **No render path** — gateway/eval only replace `{{input}}` ad-hoc in eval runner; registry is CRUD+promote |
| Eval dataset create (2 items) | **201** ✅ |
| Eval run v1-vs-v2 × 2 models | **NOT executed live** — runner uses `ProviderFactory.create_all()` (`eval_runner_service.py:126`) with **no mock-lock**: in current real mode a run would make real provider calls and burn the last quota. Earlier mock-mode UI run: completed, accuracy 1.0/1.0 (v1-vs-v1 smoke, hardcoded old UI) |

## M7 — Observability

Live metrics after M1/M2/M5 probes (Team A): `total_requests:11, p50:472.182ms, p95:712.33ms, error_rate:0.4545, cache_hit_rate:0, real_calls_used:9, real_calls_remaining:1, spend_by_team:{…:0}, token_usage_by_team:{…:858}, provider_distribution:{"groq":6,"gateway":5}`.

| Field/check | Verdict |
|---|---|
| Trace per request | ⚠️ Non-stream success+failure emit (11 traces: 6 success + 5 error incl. blocked). **Stream success emits no trace** despite recording stream usage separately in Phase 3 code path (trace emission is API-layer, success-only/non-stream) |
| Provider | Success traces now real `"groq"` ✅; **error traces hardcode `provider:"gateway"`** (pollutes distribution) |
| Tokens | ✅ provider-reported, sums exact (858) |
| ₹ cost / spend | ❌ `estimated_cost_inr:0` on every trace; `spend_by_team` all zero — cost table has no rate for `openai/gpt-oss-120b` (and mock-era rates mislabelled) despite 858 real tokens |
| Latency | ✅ measured (success ~470–712 ms incl. provider time; dashboard does not separate gateway overhead — brief G2 wants overhead p95 <50 ms excl. provider) |
| Cache hit / fallback / retry on trace | ❌ all `false/false/0` defaults (no gateway envelope plumbed) |
| Dashboard UI | Cards render Total/p50-p95/Error-Cache/Quota (progress bar, global 9/10 shown even to a brand-new signup team); **Provider Distribution card blank at zero, Spend & Tokens card is raw JSON** `{"spend_inr":{},"tokens":{}}` instead of charts/tables; auto-refresh 5s toggle present; traces table + filter present |

## M8 — Reference agent

| Check | Result |
|---|---|
| Seed demo orders (Team A) | ✅ **201** `{"seeded_orders":["ORD-100","ORD-101"]}` (composite-PK logic in current code; migration drift noted in Appendix) |
| Get order `ORD-100` | ✅ **200** Asha / Organic Tomatoes / ₹180 / delivered / 1 day / perishable |
| Get missing `ORD-999` | ✅ **404** `not_found` (team-scoped message) |
| Resolve refund (happy path) | **Not executed live** — agent calls gateway LLM with no mock-lock; would spend the last real call. Prior mock/DB unit evidence: eligible flow approved ₹180 end-to-end |
| Idempotency | **Absent in code** — duplicate resolve creates duplicate approved rows (prior review); not re-probed live (quota) |
| Traces visible | Agent trace emission exists in code (success-only) sharing C3 fabricated-metadata defects; not verified live this run |
| Gateway-only LLM | ✅ grep-verified prior passes: agent imports `GatewayService` only, no provider SDKs |

## Frontend (5173) live checks

| Flow | Result |
|---|---|
| Initial load (fresh profile) | Signup gate (Full Name/Email/Password → “Create Account & Continue”); no stale default key (key field empty) ✅; `/health/ready` 200 ×2, no console errors on load |
| **Signup E2E** | Fill + submit → **201**, toast “Account created & API key provisioned!”, JWT (296 chars) + API key (42 chars) stored, lands Home with 3D topology ✅ |
| Home 3D topology | Renders (Three.js), node buttons inspectable; visually nodes cluster tiny in a mostly-empty canvas, labels overlap — polish issue, non-blocking |
| Playground tab | Model options now **real names only**: `auto`, `Groq — openai/gpt-oss-120b`, `Gemini — gemini-4-hydrogen` (no mock-fast/strong options; `gemini-4-hydrogen` unverified upstream — likely 404 like the retired ids probed in M1). **Send not clicked** (quota) |
| API Keys tab | Expiry 7/30/90d + Generate/Refresh + table shell render; **table empty for the signup user** despite provisioned key (provisioned key ≠ listed user keys — confusing duplication) |
| Observability tab (new signup team) | 200s; all-zero cards; quota bar shows **global** 9/10; Provider Distribution blank; Spend & Tokens = raw JSON `{}` (screenshot taken) |
| Prompt Registry tab (new team) | Empty state ✅; network shows a doomed `GET /v1/prompts/refund-summary/versions` **404** on mount (hardcoded default prompt fetch) — console noise |
| Evaluation Runner tab | Model selectors (Groq vs Gemini real names), datasets/runs GET 200 (empty); **Run not clicked** (real-mode burn risk) |
| Refund Agent tab | Seed Demo Orders / Lookup Order / Resolve Refund controls present; resolve not clicked (quota) |
| Console (whole session) | Errors are the expected probe 401/403/404/503 `Failed to load resource` entries; no uncaught JS exceptions observed |

## Findings (severity order)

**[Critical — deployment config] Live backend is in real mode with cap 10 and 1 call left.** `render.yaml` (verified last pass) ships `LLM_MODE=real`, `ALLOW_REAL_PROVIDER_CALLS=true`, limit `"10"`; local process mirrors it (9 used / 1 remaining in ledger). Consequences proven live above: chaos-on-groq fails (brief expects success), explicit legacy model ids 404 without fallback, every further probe burns scarce quota. **Fix before any grading/demo: restart/deploy with `LLM_MODE=mock`, `ALLOW_REAL_PROVIDER_CALLS=false`, `REAL_PROVIDER_CALL_LIMIT=3`, `EVAL_ENDPOINTS_ENABLED=true`.** (Note: the brief text itself contains no cap-3 wording; cap 10 violates your internal plan/tests — but real-mode chaos failure violates the brief directly.)

**[Major] Explicit model catalogue is stale.** `gemini-2.0-flash` and `llama-3.1-8b-instant` both 404 upstream; UI offers `gemini-4-hydrogen` (unverified). Auto-routing to `openai/gpt-oss-120b` works. Update catalogue to currently-served ids and add a startup/catalogue test against provider model lists (mock-mode: fixture list).

**[Major] Spend is ₹0 on real usage.** Cost table lacks `openai/gpt-oss-120b` (and current Gemini ids) → `estimated_cost_inr:0`, `spend_by_team:0` despite 858 tokens. M3/M7 scoring risk. Add rates per served model; label mock-mode estimates simulated.

**[Major] Stream trace missing + fabricated stream tokens.** Successful stream consumed a real call but emitted no trace (metrics total excludes it); Phase 3 stream usage uses chunk-count estimates. Emit stream traces at stream end with provider-reported usage where adapters expose it.

**[Major] Eval runner & refund agent have no mock-lock (live-verified risk).** `eval_runner_service.py:126` `ProviderFactory.create_all()`; agent `model="mock-fast"` through gateway with no `LLM_MODE` guard. In real mode both can spend quota — evals explicitly must not (brief: evals are offline comparisons; internal plan: never consume quota). Add 422 real-mode guards (spec snippet in prior rereview).

**[Minor] Assorted:** error traces `provider:"gateway"` pollutes distribution · chaos unknown name → 403 (want 400) · explicit `mock-fast` returns default model name · SSE assembled text fragmented with newlines · prompt actor client-supplied (`e2e-sim` accepted verbatim) · prompts-tab mount 404 noise · API Keys list empty for provisioned key · Provider Distribution blank card + Spend raw-JSON card · 3D topology labels overlap/tiny nodes · token budget unsettable via eval hook · cache counters global-only.

## What was NOT executed live (quota protection) — and why

PII-before-provider chat, JSON-schema repair chat, RPM breach (needs 2 successes), INR-budget breach (first request would consume the call), repeat-prompt cache hit, eval **run**, refund **resolve**, breaker open/recovery sequence, Gemini live success. Each was instead assessed from code + prior mock-mode passes (41-test venv suite green on 2026-12-24; tooling not re-run this pass to avoid the destructive `drop_all` fixtures touching this DB). Re-run those items after restarting the backend in mock mode with a fresh DB/ledger.

## Appendix

- **Data created this session:** eval teams A (blocked_topics=["bannedword"]), BUDGET (budget_inr=0), RPM (rpm=2); prompt `refund-summary-md` v1+v2 (v2 promoted); eval dataset (2 items, Team A); seeded orders ORD-100/101 (Team A); signup user `e2e…@example.com` (key+JWT in browser localStorage only, never printed). Real provider attempts consumed: **9** (6 success + 2 explicit-model 404 + 1 stream success; chaos-simulated failure consumed none remotely but ledger counted locally — ledger shows 9 used).
- **Files referenced:** `frontend/src/App.tsx` (auth :110-141, demo-team dead code :170-191, apiFetch in `frontend/src/api.ts:10-35`), `backend/app/services/eval_runner_service.py:126`, `backend/app/services/refund_agent_service.py:49`, `backend/app/api/refund_agent.py:67-107`, `backend/app/core/config.py:21,31`, `render.yaml`.
- **Screenshots:** Home (post-signup toast + 3D topology), Observability (new-team zeros, quota 9/10 bar, raw-JSON spend card) — captured in browser session.
- **Unverifiable here:** server logs (PII-in-logs live), breaker internal state, Gemini live success (model-id 404 only), deployed (Render/Vercel) behaviour — this simulation ran the local dev servers only.

### Addendum — 2026-12-27 16:11:11 +05:30

Simulation stopped at 9/10 real-call quota by design. Headline: M1 core works live (chat/stream/tools/auth), M5 blocked-topic and M6 prompt lifecycle and M8 seed/get verified live without provider spend; M2 chaos-success fails in the current real-mode configuration; M3/M4 live breach/hit tests and M6 eval-run/M8 resolve were intentionally not executed against the real-mode backend. Restart in mock mode (cap 3) and re-run the skipped probes before submission.
