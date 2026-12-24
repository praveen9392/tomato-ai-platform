> Last updated: 2026-12-24 (+05:30) — clock time unavailable (`Get-Date` shell permission-denied; date-level timestamp only)

# Code Review — Tomato AI Platform — Up to Phase 4 (ninth pass, Phase 4 focus)

**Scope:** Cumulative Phases 1–4; Phase 4 detailed, Phases 1–3 regression-checked (Phase 3 changed materially — see REG-1); Phases 5–6 deferred. Git: HEAD `0fe83fa` (Phase 2 merged + CI); **Phase 3 work is no longer on disk** (see REG-1); Phase 4 work uncommitted (4 tracked modified: `api/gateway.py`, `core/exceptions.py`, `main.py`, `models/__init__.py`; untracked: prompts/evals/observability/refund APIs+services+models+schemas, `tests/test_phase4.py`). Mock mode only; **0 real provider calls**; `.env` never read.

**Gate: ❌ FAIL — Phase 5 must not start.** Three Blockers: (1) the entire Phase 3 implementation (budgets/RPM/cache/PII/schema governance) is absent from disk — a full regression of the cumulative Phase 3 gate; (2) the trace worker is never started, so traces never persist in the running app; (3) no Alembic migrations exist for any Phase 4 table (tests mask this with `create_all`). Phase 4's own code is a reasonable first cut (prompt versioning/promotion and eval real-mode refusal genuinely work; refund tools are deterministic), but observability fields are largely fabricated defaults and eval accuracy is inflated by construction.

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 (carry-forward) | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 (carry-forward) | 9 | 10 | 0 | 0 | 19 | 47% |
| Phase 3 (REGRESSED — see REG-1) | 2 | 2 | 17 | 0 | 21 | 10% |
| Phase 4 (this pass) | 13 | 16 | 0 | 0 | 29 | 45% |
| **Total** | **29** | **39** | **17** | **3** | **88** | **33%** |

Tooling headline: venv pytest **26 passed, 0 skipped** (Phase 1/2 + Phase 4 tests; Phase 3 tests deleted with the code); ruff green both scopes; **mypy FAIL — 28 errors in the new Phase 4 files**; audit.py 7 minors.

---

## REG-1 (Blocker): Phase 3 implementation is missing from disk

Since the last pass, `services/{governance,guardrails,semantic_cache}.py`, `tests/test_phase3_governance_cache_guardrails.py`, migration `a02e6a1ad9d6`, `Team.token_budget`, cache settings, `response_format`, and `OutputValidationError` have all disappeared (glob/grep-verified: zero `token_budget`/`governance`/`guardrails` hits in `backend/app` outside observability's own redaction helper). `gateway_service.py` is byte-identical to the Phase 2 committed version (blocked-topics + quota/resilience only); `authentication.py` reverted to Phase 2 (no `api_key_id` state). Whether this was an accidental reset or an intentional restart, the cumulative Phase 3 acceptance (budgets, RPM, semantic cache, PII redaction, schema validation+repair) **does not exist in the running app**. Phase 3 recount: Done 2 (T11 blocked topics — retained in gateway, A5), Partial 2 (T5 usage model exists with no writer; A7 metrics endpoint exists via Phase 4 dashboard), Missing 17 (all other Phase 3 tasks/acceptance). Restore Phase 3 from history/stash or re-implement before any Phase 5 work; do not build Phase 5 on a missing Phase 3.

---

## Phase 4 table

| Item | Status | Evidence (file:line / test) | Gap / fix |
|---|---|---|---|
| A1 Versioned prompts (name, variables, metadata) | ✅ Done | `models/prompt.py:11-54` (template + version, `variables` JSON, `metadata_json`, unique (team,name)/(prompt,version)); create API `api/prompts.py:33-50`; test creates v1/v2 (`test_phase4.py:56-104`, passed on real DB) | Tables have **no migration** (B-MIG). |
| A2 New version does not change active | ✅ Done | `prompt_service.py:37-49` creates with `is_active=False`; test asserts active stays v1 after v2 create (`:86-104`) | Concurrency: max+1 race → unique violation 500 (Minor). |
| A3 Activation/promotion without deploy | ✅ Done | `POST /v1/prompts/{name}/versions/{v}/promote` (`api/prompts.py:74-90`) → `prompt_service.py:52-91`; test promotes v1 live | Concurrent promotes can leave two actives (no partial unique index) — Minor. |
| A4 Who/when recorded | ⚠️ Partial | `promoted_by`/`promoted_at` set at promote (`prompt_service.py:87-88`, UTC-aware ✓), `created_by` stored; test asserts alice/non-null (`:81-84`) | Actor is **client-supplied payload strings** (`schemas/prompt.py:13,17`), not the authenticated identity — any key holder can claim any actor. Derive from auth (team/key id) instead. |
| A5 Variable substitution (registry variables) | ⚠️ Partial | `variables` stored (`prompt.py:44`); the only substitution in the codebase is eval runner's hardcoded `{{input}}` replace (`eval_runner_service.py:61`) | No render/resolve path: gateway never consumes prompt templates, no substitution API, missing/extra-variable handling undefined. Registry is standalone CRUD. |
| B1 Datasets + expected outcomes stored | ✅ Done | `EvalDataset` model (`models/evaluation.py:11-26`, items JSON, team-scoped unique); create/list API (`api/eval_runner.py:18-59`); test creates dataset (`:124-136`) | No migration (B-MIG). `items` typed `list[dict[str,str]]` — shape enforced at API by `EvalDatasetItem` ✓ (`schemas/eval_runner.py:7-9`). |
| B2 Compare prompt versions × two model configs | ⚠️ Partial | `run_evaluation` compares version A/B × model A/B (`eval_runner_service.py:93-165`); test runs both configs (`:138-156`) | Comparison is nominal: both configs run the same `MockProvider` echoing the prompt, so differences are prompt-text echo artefacts, not model behaviour (inherent to mock, but accuracy maths below make it actively misleading). |
| B3 Accuracy/latency/cost computed | ⚠️ Partial 🔒-correctness | Accuracy: substring match **or expected-in-rendered-prompt counts as pass** (`eval_runner_service.py:74`); latency: real `perf_counter` (`:62-69`) ✓; cost: tokens × single flat 0.05 ₹/1K (`:13,80`) regardless of model | Accuracy is inflated by construction (expected often appears in the rendered input; mock echoes input). Remove the `rendered` clause; assert actual accuracy values in tests (current test asserts only key presence, `:154-156`). |
| B4 Mock by default | ✅ Done | Single `MockProvider()` instance for both configs (`:128`); `results["mode"]="mock"` (`:145`); test asserts (`:153`) | — |
| B5 Refuses real mode; never consumes quota | ✅ Done | Guard at entry: `LLM_MODE != "mock"` → `ValidationError` 422 (`:105-108`); execution uses local `MockProvider` only — no gateway/quota imports in the module (grep-verified); test monkeypatches real mode → 422 (`:158-170`, passed) | Guard reads the settings singleton — in-process monkeypatching can bypass it (test-only vector; no client-reachable path). |
| B6 Reports persisted + retrievable | ⚠️ Partial | `EvalRun` persisted with `results_json` (`:151-165`); list/get APIs team-scoped (`api/eval_runner.py:94-139`, service `:168-187`) | Retrieval untested (test covers create only); `status` is always `"completed"` (no failure state persisted when a run throws mid-way — exception propagates, no row). No migration (B-MIG). |
| C1 Trace emission without blocking chat | ⚠️ Partial | `emit_trace` is sync `put_nowait` on bounded queue (`observability_service.py:54,96-99`: full → warn+drop, never raises into caller) ✓ non-blocking by construction | Emission sites cover **only successful non-streaming chat** (`api/gateway.py:61-76`, after success) and successful agent resolves (`refund_agent_service.py:62-76`). Failures, streams, blocked/budget rejections emit **nothing** — error_rate/cache metrics can never see them. |
| C2 Queue/worker async persistence | ⚠️ Partial 🔒 | Bounded queue (1000) + worker loop with logged-drop on persist failure (`observability_service.py:54,125-133`); `flush_traces` test helper (`:153-163`) | **Worker is never started:** `start_trace_worker` has zero callers (grep: definition only, `observability_service.py:136`); `main.py` has no lifespan/startup hook. In the running app traces accumulate until drop-at-1000 and are never persisted (tests pass only because they call `flush_traces()` manually, `test_phase4.py:193`). Shutdown drain also unwired (`stop_trace_worker` unused). |
| C3 Fields populated (request/team/route/provider/model/tokens/cost/latency/cache/fallback/retry/status) | ⚠️ Partial 🔒 | Model/payload carry every field (`models/trace.py:16-33`, `observability_service.py:35-51`); tokens from `resp.usage` ✓ (`api/gateway.py:67-68`) | Provider/cost/latency/cache_hit/fallback_used are `getattr(resp, …, default)` on `ChatCompletionResponse`, which has none of those attributes → **always** `"mock"` / `0.0` / `0.0` / `False` / `False` (`api/gateway.py:65-73`, same pattern in agent `:61-73`); `retry_count` hardcoded 0; `status` always `"success"` (only success emits). Dashboard numbers derived from these are hollow (see C5). |
| C4 Redaction before trace creation | ⚠️ Partial 🔒 | Preview-only storage (≤200 chars, `:25-32,94`); patterns for Bearer/keys/email/phone — test asserts those three (`test_phase4.py:177-183`) | **PAN and Aadhaar patterns absent** from `_SECRET_PATTERNS` (`observability_service.py:17-22`) — a PAN/Aadhaar in the last user message lands verbatim in `trace_events.redacted_prompt_preview`. (Phase 3's fuller guardrails module is deleted, REG-1.) |
| C5 Dashboard metrics (p50/p95, error rate, spend/tokens by team, cache hit rate, provider distribution) | ⚠️ Partial | Maths: nearest-rank percentile (`:166-171`, empty→0 ✓), error/cache ratios (`:209-210`), per-team spend/tokens + provider counts (`:188-198`), team-scoped via API (`api/observability.py:48-55`); test asserts keys + `total_requests>=1` | Inputs hollow (C3): p50/p95 always 0.0, spend always 0, error_rate always 0, cache_hit_rate always 0, provider distribution always `{"mock": n}`. Loads **all** team traces unbounded (`:178-181`, RL-8). |
| C6 Real-call quota used/remaining | ✅ Done | Reads `RealProviderQuota` ledger row from DB (`observability_service.py:200-203`), `remaining = max(0, max-used)`; test asserts keys present | Uses DB `max_attempts` only — quota enforcement uses `min(db, settings)` (`quota_service.py:43`); if they diverge the dashboard overstates remaining (minor). |
| D1 Mock orders/refunds store | ⚠️ Partial | Models (`models/refund.py:11-46`, team-scoped order PK `order_id` globally unique — see Minor), tools read/write them; endpoint test seeds an order row directly (`test_phase4.py:250-261`) | No seed data anywhere (no seed code/fixtures in app), **no migration** (B-MIG). Order PK is global `order_id` (not composite with team) — team B cannot have its own ORD-100, and `get_order` scoping is by query filter only. |
| D2 Tools implemented with policy rules | ✅ Done | `refund_tools.py`: `get_order` (team-scoped, NotFound), `get_refund_policy` (perishable 2d / non-perishable 14d, reason lists `:23-41`), `check_refund_eligibility` (cancelled→full, not-delivered→ineligible, window, reason match `:44-91`), `create_refund_request` (`:94-116`) — all deterministic pure/DB functions | Policy is a code-constant dict (acceptable for a mock reference app; not data-driven). Reason matching is substring (`:78`) — "not damaged" would match "damaged" (Minor). |
| D3 Every LLM interaction through gateway | ✅ Done | Agent's only LLM call is `gateway.chat_completion(...)` (`refund_agent_service.py:53-59`) with the authenticated team; no provider SDK/adapter imports in agent modules (grep: `refund_agent_service` imports `GatewayService` only; `refund_tools` imports models only) | — |
| D4 Deterministic tools, independently tested | ⚠️ Partial | Eligibility unit-tested (eligible + expired, `test_phase4.py:205-232`); agent endpoint happy-path (`:236-273`) | `get_order`, `get_refund_policy` (as used), `create_refund_request` have no direct unit tests; agent scenarios for ineligible/missing-order untested at endpoint level. |
| D5 Mock LLM by default | ✅ Done | Agent requests `model="mock-fast"` (`refund_agent_service.py:33`) through mock-mode factory; endpoint test asserts `gateway_provider == "mock"` (`:273` — note: passes via the same `getattr` default as C3, not real tracking) | — |
| D6 Agent traces visible in observability | ⚠️ Partial | Agent emits a trace (`refund_agent_service.py:62-76`, route `/v1/agents/refund/resolve`) | Same defects as C2/C3: worker never started (trace invisible in prod), provider/cost/latency fabricated defaults, no tool-step fields linking eligibility decision steps. |
| AP1 Prompts compared + promoted without deploy | ✅ Done | Prompt test (promote live, v2 inactive) + eval comparison test both passed on real DB | — |
| AP2 Eval reports include accuracy/latency/cost comparisons | ⚠️ Partial | Keys present and persisted (`results_json`) | Accuracy inflated (B3); test asserts key presence only, never values. |
| AP3 Eval jobs do not call real providers | ✅ Done | Guard + mock-only construction + 422 test (B5) | — |
| AP4 Trace persistence does not block chat response | ⚠️ Partial | `put_nowait` + drop-on-full ✓ (code-level proof) | Persistence itself unwired in prod (C2) — acceptance half-met. |
| AP5 Dashboard shows team spend + core metrics | ⚠️ Partial | Endpoint exists, team-scoped, maths correct | Inputs hollow (C3/C5): spend/latency/error/cache/provider values are constants. |
| AP6 Refund agent resolves representative cases | ⚠️ Partial | Happy path end-to-end via API (approved ₹180, `test_phase4.py:263-273`) | Only 1 of 4 representative cases (eligible) tested end-to-end; ineligible/missing-order/edge cases unit-or-untested; **no idempotency** — re-resolving creates duplicate approved refund rows (no uniqueness check in `create_refund_request`, `refund_tools.py:94-116`), and the row is committed *before* the LLM call (`refund_agent_service.py:22-30` vs `:53-59`) so an LLM failure leaves an orphan approved refund + a 500 to the client. |
| AP7 Agent never calls providers directly | ✅ Done | D3 grep evidence | — |

**Phase 4 recount: Done 13 / Partial 16 / Missing 0 / Untested 0 = 29.**

---

## Findings by severity

### Blockers

**[Blocker] REG-1 — Phase 3 is gone from disk (cumulative regression).** Budgets/RPM (governance), semantic cache, PII guardrails, schema validation/repair, `token_budget` column + migration, and their 14 tests are all absent; `gateway_service.py` is the Phase 2 version. Cumulative Phase 3 acceptance (budgets, RPM, cache, redaction, repair) currently fails in the running app. Restore from git history/stash (the files existed last pass — they are recoverable) and re-verify, or formally restart Phase 3. Nothing in Phase 4 compensates: observability has its own narrower redaction, and there is no budget/RPM enforcement anywhere (grep: `token_budget`/`check_team_budgets` — zero hits in `app/`).

**[Blocker] B-C1 — Trace worker is never started, so traces never persist in the running app (`observability_service.py:136-163`, `main.py` has no lifespan/startup call).** `start_trace_worker`/`stop_trace_worker` have zero callers (grep-verified); the only persistence path exercised anywhere is the test-only `flush_traces()`. In production the bounded queue fills at 1,000 and traces are dropped with a warning — dashboard/traces endpoints stay empty. Fix: wire lifespan in `main.py`:
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    observability_service.start_trace_worker()
    yield
    await observability_service.stop_trace_worker()  # drain-or-cancel policy stated in code
app = FastAPI(..., lifespan=lifespan)
```
(and decide drain semantics: cancel drops queued traces — either drain via `flush_traces()` on shutdown or document drop-on-shutdown.)

**[Blocker] B-MIG — No Alembic migrations for any Phase 4 table.** `alembic/versions/` contains only the three Phase 1–2 revisions (glob-verified); `prompt_templates`, `prompt_versions`, `eval_datasets`, `eval_runs`, `trace_events`, `mock_orders`, `refund_requests` have models but no migration. Tests mask this: fixtures `drop_all`/`create_all` from `Base.metadata` against the dev DB (`test_phase4.py:21-27`) — which is also destructive (see Major M-T1). Fix: autogenerate + commit the Phase 4 migration (and restore the Phase 3 `token_budget` migration with REG-1), then base tests on `alembic upgrade head` against a scratch DB.

### Majors

**[Major] C3 — Trace fields are fabricated defaults in the running app** (`api/gateway.py:65-73`, `refund_agent_service.py:61-73`). `ChatCompletionResponse` has no `provider`/`cost_inr`/`latency_ms`/`cache_hit`/`fallback_used` attributes, so `getattr(resp, …, default)` always yields `"mock"`/`0.0`/`0.0`/`False`/`False`, and `retry_count` is hardcoded `0` (`api/gateway.py:73`). Dashboard p50/p95/spend/provider-distribution/error-rate are therefore constants (0 / `{"mock": n}`). Fix: return routing metadata from `GatewayService` (e.g. a result envelope `(response, provider, fallback_used, retry_count, latency_ms)` measured in the gateway) and emit from that; measure latency around `_invoke_provider`.

**[Major] B3 — Eval accuracy counts the expected string appearing in the *prompt* as a pass** (`eval_runner_service.py:74`: `expected in content.lower() or expected in rendered.lower()`). With the mock echoing its input and datasets whose expected tokens appear in inputs (the test's own `expected="mock"`), accuracy is inflated to near-1.0 regardless of model behaviour. Remove the `rendered` clause and assert actual accuracy values in tests.

**[Major] C4 — Trace redaction misses PAN/Aadhaar** (`observability_service.py:17-22`: Bearer/keys/email/phone only). `prompt_preview` is the raw last user message (≤200 chars) redacted by these patterns → PAN/Aadhaar identifiers persist into `trace_events` and out via `/v1/observability/traces`. Fix: reuse a single redaction helper (the Phase 3 guardrails patterns, once restored) for trace previews; add PAN/Aadhaar asserts to the observability test.

**[Major] D — Refund side-effect precedes the LLM call and is not idempotent** (`refund_agent_service.py:22-30` vs `:53-59`; `refund_tools.py:94-116`). The refund row is committed before the gateway call; an LLM failure propagates as 500 leaving an approved row behind, and re-resolving the same order creates duplicate approved refunds (no uniqueness/idempotency key). Fix: check for an existing request for (team, order) before creating (return it), and/or create the row after a successful summary (or wrap: on LLM failure mark the row `pending`/`failed`).

**[Major] M-T1 — Phase 4 test fixtures drop and recreate ALL tables on the real dev DB** (`test_phase4.py:21-27`: `drop_all`/`create_all` via the app engine from `.env` `DATABASE_URL`). Running the suite wipes dev data; in CI (no PG service defined) it errors — which is why CI excludes the sibling PG test but *includes* these, so CI would fail at fixture setup today. Fix: scratch test database created/dropped by the fixture (or testcontainers), never the configured dev DB.

**[Major] M-typing — mypy fails with 28 errors in the new Phase 4 files** (system mypy; venv lacks mypy entirely). Dominant classes: `team_id: str` annotations vs `UUID` callers across prompt/eval/refund services+APIs (~15), `prompts.py:18` `_to_version_response(ver: object)` (10 attr-defined), `float(object)` ×2, `int(object)` with wrong-code ignore (`refund_tools.py:65`). Fix: annotate `team_id: uuid.UUID` end-to-end (matches models), type `_to_version_response(ver: PromptVersion)`, and type the metrics dicts (`dict[str, object]` → `TypedDict`/cast at the boundary). Runtime works (SQLAlchemy coerces), so this is type-safety debt, correctly caught by the checker the project now runs.

### Minors

- **[Minor] A4** — `created_by`/`promoted_by` are client-supplied strings (`schemas/prompt.py:13,17`); derive actor from auth context (team name / key prefix) server-side.
- **[Minor] A5** — no variable substitution/render path exists (registry is CRUD-only; eval runner hardcodes `{{input}}`). Either add `render_prompt` with missing-var errors or document registry-only scope.
- **[Minor] Prompt races** — version allocation is max+1 read-then-insert (`prompt_service.py:32-46`) and promotion deactivates in Python (`:72-88`): concurrent calls can hit the unique constraint (500) or leave two actives. DB-level guard (partial unique index on active) or `SELECT … FOR UPDATE` on the template row.
- **[Minor] C5/RL-8** — `get_dashboard_metrics` loads every trace row for the team into memory (`observability_service.py:178-181`); push aggregates into SQL (`func.percentile` approximations aside, at minimum spend/tokens/counts in SQL). Quota remaining uses DB `max_attempts` only, diverging from enforcement's `min(db, settings)` (`quota_service.py:43`).
- **[Minor] D2/D4** — reason matching is substring (`refund_tools.py:78`: `"not damaged"` matches `damaged=str`); `get_order`/`get_refund_policy`/`create_refund_request` lack direct unit tests; missing-order agent path untested end-to-end.
- **[Minor] FN002** — `run_evaluation` 73 lines, `resolve_refund_case` 79 lines (audit.py): extract `_run_config_comparison` / split resolve into decide→persist→summarize steps (also fixes the D ordering seam).
- **[Minor] `semantic_cache` is deleted with Phase 3 (REG-1)** — listed here only to say the Phase 3 minors (unbounded entries, lexical embeddings) are moot until restoration.
- **[Nit] `api/prompts.py:18`** — `_to_version_response(ver: object)` + attribute access; type it `PromptVersion` (also clears 10 mypy errors).

### What Phase 4 does well

Prompt versioning semantics are correct and honestly tested (inactive-on-create, promote switches active, audit fields populated); eval real-mode refusal is structural (mock-only construction) not just a flag check; trace queue is bounded with logged drops (not silent); refund tools are deterministic and team-scoped; agent LLM access genuinely goes through the gateway with the caller's team. The failures are wiring completeness (worker/migrations/metadata plumbing), not concepts.

---

## Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status/log/diff` | HEAD `0fe83fa`; Phase 3 deleted from disk (REG-1); Phase 4 uncommitted (4 tracked modified + 13 untracked files) |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **26 passed, 0 skipped**, 1 warning, exit 0, 3.21s (suites: Phase 1/2 tests + `test_phase4.py` 5 tests; **no Phase 3 tests exist on disk**) |
| `python -m pytest -q` (system Python) | Not re-run (venv authoritative) |
| `.venv\Scripts\ruff.exe check app tests` / `ruff check .` | **All checks passed!** (both scopes) |
| `python -m mypy app` (system, 1.11.0, `[tool.mypy]`+pydantic) | **FAIL — 28 errors in 8 files** (`team_id` str/UUID mismatches ~15, `prompts.py:20-29` object attrs ×10, `float/int(object)` ×3) |
| `.venv\Scripts\python.exe -m mypy app` | Not run — mypy still not installed in venv (manifest lists it; env not rebuilt) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **7 minor, 0 blocker/major** (52 files): EX005 ×3 (carried), FN003 ×1 (`api/gateway.py:24`), FN002 ×3 (`run_evaluation`, `resolve_refund_case`, Phase 4 test). Banner-comment minors gone with the deleted Phase 3 test file. |
| CI (`.github/workflows/ci.yml`, unchanged) | pytest-only, provisioned env, real-PG test excluded, no fail-on-skip; Phase 4 tests need live PG (`drop_all` on configured DB) and would fail in CI as-is (no PG service) — unexecuted here |
| `Get-Date` | Not run — shell permission denied; date-level timestamp (2026-12-24, +05:30) |

Mock mode only; 0 real provider calls by this review; `.env` never read.

---

## Must-fix-before-Phase-5 vs can-defer

**Must fix (gate blockers, smallest first):**
1. **REG-1:** restore/re-implement Phase 3 (governance/guardrails/cache + migration + tests) — cumulative gate cannot pass on a missing phase. If intentional, re-scope explicitly and re-baseline.
2. **B-C1:** wire trace worker lifecycle in `main.py` lifespan (start on boot, drain-or-drop policy on shutdown) + a test that traces persist *without* calling `flush_traces()`.
3. **B-MIG:** Alembic migration(s) for all Phase 4 tables (+ restored Phase 3 `token_budget`); make tests run migrations on a scratch DB instead of `drop_all` on the dev DB (also fixes M-T1/CI).
4. **C3:** plumb real routing metadata (provider/model/latency/cost/fallback/retry) from gateway → trace payload; emit traces on failure/stream paths too (or document success-only as deliberate).
5. **C4:** add PAN/Aadhaar (and reuse one redaction helper) for trace previews + asserts.
6. **B3:** remove the `expected in rendered` accuracy clause; assert metric values in tests.
7. **D:** idempotent refund creation + persist-after-successful-summary ordering; ineligible/missing-order agent tests.
8. **M-typing:** fix the 28 mypy errors (UUID annotations end-to-end, typed `_to_version_response`); install mypy in the venv (manifest already lists it).

**Can defer (minors):** prompt actor-from-auth (A4), variable substitution API (A5) or explicit registry-only scope note, prompt race guards, dashboard SQL aggregation + effective-cap remaining, reason substring matching, `get_order` global-PK shape, FN002 extractions, plus all carried Phase 1–3 minors from prior reports (EX005 log-and-raise ×3, AppBase handler exc_info/code, repository translation, provider parse wrap, HTTPException reshaping, validator-depth note from Phase 3 rereview — moot while Phase 3 is deleted, lookup disposal, masked-prefix/HMAC, Float money, content-parts, shared httpx, X-Request-ID sanitisation, statement timeout, fake-clock test, generic-500 test).

---

## Appendix

**Files reviewed:** plan Phase 4 section (A–D + acceptance); all five baseline reports; git status/log/diff vs `0fe83fa`; Phase 4 models (`prompt`, `evaluation`, `trace`, `refund`, `__init__`), schemas (`prompt`, `eval_runner`), services (`prompt_service`, `eval_runner_service`, `observability_service`, `refund_agent_service`, `refund_tools`), APIs (`prompts`, `eval_runner`, `observability`, `refund_agent`, `gateway`), `core/exceptions.py`, `main.py` (router wiring), `tests/test_phase4.py` (full); Phase 3 absence verified by glob/grep (`governance|guardrails|semantic_cache|token_budget` — zero hits in `app/`); `alembic/versions/` inventory (3 Phase 1–2 files only); `.github/workflows/ci.yml`, `pyproject.toml`, `requirements.txt`. Phases 1–2 regression-checked via suite + greps (counts carried).

Deferred (not audited): Phase 5–6 — not specified / upcoming.

**Carried-item one-liners (from prior gates):** migration-from-empty — still open (Phase 4 tests use `create_all`, CI excludes the PG test); hash-storage read-back — still open; CI fail-on-skip — still open (workflow exists, provisioned, pytest-only, no skip guard); venv mypy installed — still open (in manifest, not in venv); breaker-HTTP behaviour + streaming-error tests — still open. Exception-focus must-fixes (from `...-exceptions-clean-code.md` §9): de-log service layers — still open (EX005 ×3 remain in `authentication.py`, `team_service.py`, `api/evaluation.py`); repository SQLAlchemy translation — still open; provider parse wrap — still open; AppBase handler exc_info-by-status + `exc.code` — still open; generic-handler explicit exc_info + test — still open; HTTPException reshaping — still open; retry/governance-skip logging — still open (retry silent; governance module deleted with Phase 3).

**Unverifiable in this run:** CI execution (workflow inspected; Phase 4 PG-dependent tests would need a service — not present); trace persistence against a real DB through the worker (worker unwired; test uses manual flush); quota/dashboard consistency against a seeded ledger row (mocked by absence); exact clock time (Get-Date denied); committed state (Phases 3–4 work uncommitted/absent respectively — Phase 3 deletion unexplained by git history at `0fe83fa`).

### Addendum — 2026-12-24 (+05:30, time unavailable)

Ninth-pass summary: Phase 4 is a credible first cut — prompt registry semantics (inactive-on-create, promotion with audit fields) and the eval runner's structural mock-only execution genuinely work and are tested on a real DB, and the refund tools are deterministic and team-scoped. But the cumulative gate fails hard: **the entire Phase 3 implementation is missing from disk** (REG-1 — budgets/RPM/cache/guardrails/schema all gone, gateway back to Phase 2 shape), the **trace worker is never started** so observability persistence does not happen in the running app, **no migrations exist** for any Phase 4 table (tests mask this by `create_all` on the dev DB), trace metadata fields are fabricated defaults (provider/cost/latency/cache/fallback all constant), eval accuracy is inflated by a prompt-substring clause, and trace redaction misses PAN/Aadhaar. Counts: Phase 4 Done 13 / Partial 16 of 29; cumulative Done 29 / Partial 39 / Missing 17 / Untested 3 of 88. Tooling: venv pytest 26 passed, ruff green, mypy FAIL (28 errors, all in new Phase 4 files), audit.py 7 minors.

**Gate decision: ❌ FAIL — Phase 5 must not start until REG-1 (restore Phase 3), trace-worker wiring, Phase 4 migrations, and the §5 must-fixes are closed; Phase 4's concepts are sound but its persistence/observability wiring is not yet real.**
