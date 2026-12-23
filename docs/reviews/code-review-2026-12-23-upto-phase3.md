> Last updated: 2026-12-23 (+05:30) — clock time unavailable (`Get-Date` shell command permission-denied; date-level timestamp only)

# Code Review — Tomato AI Platform — Up to Phase 3 (sixth pass, Phase 3 focus)

**Verdict (scope):** Auditing cumulative Phase(s) 1–3 (from `upto phase3`); Phase 3 detailed, Phases 1–2 regression-checked; Phases 4–6 deferred, not audited (one line in Appendix). Spec: `tomato_ai_platform_phase_wise_plan.md` Phase 3 tasks + acceptance checks, §1/§4 quota policy, §1.5/§6 rules; `clean-production-python` RL-1…RL-12. Baselines: the five `...-upto-phase2*.md` reports (HEAD was `c40e465` with Phase 2 uncommitted; **now Phase 2 is committed and merged** — HEAD `0fe83fa Merge pull request #1 from praveen9392/feat/phase-2-providers-routing`, with CI commits `c722f35`/`4e4f733` and `0a27799 feat(gateway): add providers, routing, resilience, quota gate, docs, and CI`). Phase 3 work is the uncommitted diff on top: new `services/{governance,guardrails,semantic_cache}_service.py`, migration `a02e6a1ad9d6` (token_budget), gateway pipeline wiring, `tests/test_phase3_governance_cache_guardrails.py` (14 tests). Mock mode only; **0 real provider calls**; `.env` never read.

**Gate: ❌ FAIL — Phase 4 must not start.** Two Blockers in the new Phase 3 code: usage records are flushed but never committed (budgets can never trigger in the running app), and the streaming path bypasses the entire Phase 3 pipeline including PII redaction. Counts (denominator = P1 19 + P2 19 + P3 21 = 59 rows):

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 (carry-forward) | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 (carry-forward) | 9 | 10 | 0 | 0 | 19 | 47% |
| Phase 3 (this pass) | 6 | 15 | 0 | 0 | 21 | 29% |
| **Total** | **20** | **36** | **0** | **3** | **59** | **34%** |

Tooling headline: venv pytest **35 passed, 0 skipped**; ruff green at both scopes; mypy green (system); audit.py 22 minors (16 are banner comments in the new test file). The Phase 3 unit/endpoint tests are genuinely passing — but several assert mock-level behaviour that does not survive contact with the real session lifecycle (B1).

---

## Phase 3 table

| Item | Status | Evidence (file:line / test) | Gap / fix |
|---|---|---|---|
| T1 Per-team token budget | ⚠️ Partial 🔒 | Check pre-provider (non-stream): `gateway_service.py:148` → `governance_service.py:58-74` (`SUM(total_tokens) >= token_budget` → 429); field `models/team.py:24` + migration `a02e6a1ad9d6:24`; unit test `test_team_token_budget_exceeded_raises_429` passed (mock DB) | **Never triggers in prod:** usage flushed, never committed (B1). No in-flight estimate/reservation — concurrent requests all pass the check (M4). Streaming: not checked (B2). |
| T2 Per-team INR budget | ⚠️ Partial 🔒 | `governance_service.py:76-80`; cost estimate `:25-28` (per-provider ₹/1K table `:17-22`); unit test `test_team_inr_budget_exceeded_raises_429` passed | Same B1/B2 defects. Money is `Float` end-to-end (budget_inr, estimated_cost_inr) — carried minor. Mock-mode providers named gemini/groq are costed at real rates (labelled simulated ✓, amount overstated). |
| T3 Per-key RPM limits | ⚠️ Partial | Limiter `governance_service.py:31-55` (sliding window, per-string bucket); unit `test_per_key_rpm_limit_raises_429` passed; endpoint `test_gateway_endpoint_rpm_limit_returns_429` passed | **Wired per-team, not per-key:** `gateway_service.py:145-147` uses `api_key_id or team.id`, and the API layer never passes `api_key_id` (`api/gateway.py:52-58`; `get_current_team` returns only `Team`, losing the `APIKey` id). Two keys of one team share a bucket. Streaming: no RPM check (B2). |
| T4 Clear 429s (budget + RPM) | ⚠️ Partial | `RateLimitOrBudgetError` 429 (`core/exceptions.py`, carried) rendered by `main.py` handler; RPM endpoint test asserts 429 + message; budget unit tests assert 429 + message | Budget 429 unobservable in prod (B1) and on streams (B2). No `Retry-After` header anywhere (minor). RPM is recorded *before* the budget check, so budget-rejected requests still burn RPM quota (M5). |
| T5 Usage tracking by team/key/provider/model/request | ⚠️ Partial 🔒 | `record_usage` (`governance_service.py:83-116`) called post-provider with team/provider/model/request_id (`gateway_service.py:176-186`); unit test asserts fields + simulated flag (mock DB) | **Persistence broken:** flush-only, session closes uncommitted (B1). `api_key_id` always `None` in app wiring (T3 root cause) — usage-by-key impossible. Streaming records nothing. Cache hits record nothing (acceptable, but undocumented). |
| T6 Provider-reported vs mock usage; simulated labelling | ⚠️ Partial | Uses `response.usage` verbatim (`gateway_service.py:183-185`) — provider-reported for real adapters, deterministic fixture for mocks ✓; `is_simulated = LLM_MODE=="mock" or provider=="mock"` (`governance_service.py:99`), asserted in test | Mock-mode providers are named `gemini`/`groq`, so cost uses real rates (`:17-22`) while label says simulated — amount contradicts label (minor). Streaming usage (available inside fake-stream adapters) never recorded. |
| T7 Semantic cache (embeddings, threshold, TTL, team-scoped, metrics) | ⚠️ Partial | Hashing-trick embeddings + cosine: `semantic_cache.py:15-43`; threshold/TTL from settings `core/config.py:31-32` (`Field(0.85,ge=0,le=1)`, `Field(300,ge=1)`); team-keyed store `:75,85-133`; metrics `:135-146` + endpoint `api/gateway.py:61-68`; cache test (hit/threshold/TTL/isolation) and metrics-endpoint test passed | Embeddings are lexical feature-hashing, not a semantic model (deterministic ✓ for mock, but similarity is token overlap). Lookup key ignores tools/temperature/`response_format` → wrong-answer serving (M3). Unbounded per-team entry lists, prune-on-access only (RL-8 minor). TTL has no upper bound (minor). |
| T8 Prevent cross-team cache leakage | ✅ Done | Entries partitioned by `team_id` (`semantic_cache.py:75,93,133`); lookup only within requesting team; test asserts Team B miss on Team A's entry (`test_phase3…:248-250`, passed) | Metrics endpoint exposes *global* counts to any authenticated team (counts only — minor, M12). |
| T9 PII redaction before provider (phone/email/Aadhaar/PAN) | ⚠️ Partial 🔒 | Patterns `guardrails_service.py:10-24`; applied to a deep copy before provider call, non-stream (`gateway_service.py:151,168`); tests assert all 4 types absent from provider-received prompt **and** logs (`:299-350`, passed) | **Streaming sends raw PII to provider** (B2). Format gaps (M6): `+91 98765 43210` (5-5 split) unmatched, lowercase PAN unmatched, PII inside `tool_calls[].function.arguments` untouched (content-only, `:27-33`). |
| T10 Logs/traces redacted only | ⚠️ Partial | Gateway logs carry team/model/provider only; caplog test asserts no PII in logs (non-stream, passed) | Log side is clean; the leak is provider-side on streams (B2). Trace persistence is Phase 4 (deferred) — nothing to audit yet. |
| T11 Blocked-topic checks | ✅ Done | Non-stream: `guardrails_service.py:36-47` first in pipeline (`gateway_service.py:144`); stream: `prepare_stream` retains `_check_blocked_topics` (`gateway_service.py:58-68,209`). Unit + endpoint 403 tests passed (`:358-389`) | Substring semantics (whitespace-split/encoded variants bypass — inherent, minor). Duplicated logic between `check_blocked_topics` and legacy `_check_blocked_topics` (minor DRY). |
| T12 JSON-schema validation | ⚠️ Partial | `validate_json_response` (`guardrails_service.py:65-94`): type object/array + top-level `required` only; extraction for `json_schema`/`json_object` (`:50-62`); applied post-provider non-stream (`gateway_service.py:173-175`); valid-case test passed | Not full JSON Schema: nested properties/types/enums/patterns pass undetected. Streaming: no validation. Tool-call responses (content `None`) with `response_format` always fail → repair → 422 (edge). |
| T13 Exactly one mock repair; no extra real calls | ⚠️ Partial | `validate_or_repair_response` (`guardrails_service.py:97-133`): single `MockProvider` attempt (`:110-124`), never a real adapter/quota path ✓; invalid-twice test asserts exactly 1 repair call + 422 (`:411-437`, monkeypatched repair) | **Production repair can never succeed:** real `MockProvider` replies plain text `[mock:mock] Repair invalid JSON…` (`mock.py:60`), never valid JSON — every invalid response deterministically ends in 422 and no repaired-success test exists. Repair-token usage unrecorded (minor, moot while dead). |
| A1 Team A cannot read Team B cache | ✅ Done | T8 evidence; isolation test passed | — |
| A2 Over RPM/budget → clear 429 | ⚠️ Partial 🔒 | RPM: endpoint test ✓. Budget: unit tests only (mock DB) | Budget 429 unreachable in prod (B1) and on streams (B2). |
| A3 Usage/cost associated with correct team | ⚠️ Partial | `team_id` bound from authenticated team (`gateway_service.py:178`); fields asserted in unit test | Persistence broken (B1); key dimension always `None`; streams record nothing. |
| A4 PII redacted pre-provider, absent from logs | ⚠️ Partial 🔒 | Non-stream provider+log assertions pass | Stream path raw (B2); format gaps (M6). |
| A5 Blocked topics rejected per policy | ✅ Done | Unit + endpoint 403 tests pass; both paths enforce pre-provider | — |
| A6 Invalid structured output → 1 repair → clear error | ⚠️ Partial | Exactly-one-attempt + 422 proven (monkeypatched repair double) | Repair never succeeds with the real `MockProvider` (T13); validator is a subset (T12). |
| A7 Cache hit-rate metrics visible | ✅ Done | `GET /v1/cache/metrics` test asserts hits/misses/hit_rate (`:267-291`, passed); counters in `semantic_cache.py:76-77,110-146` | Global (not per-team) counts; endpoint sits under `/v1` (minor). |
| A8 Tests run without Google/Groq calls | ✅ Done | 35 passed in venv with `LLM_MODE=mock` (test `test_llm_mode_is_mock` `:445-446`); real adapters gate-tested in prior passes | — |

**Phase 3 recount: Done 6 (T8, T11, A1, A5, A7, A8) / Partial 15 / Missing 0 / Untested 0 = 21.**

**Phases 1–2 regression:** no count changes. Quota reserve/complete both paths intact (`gateway_service.py:99-132,200-265`), mock factory, Groq/Gemini gates + header keys, no-real-fallback/retries (real-mode raise `gateway_service.py:193-194`), chaos, routing catalog, health/settings/error-handler tests all pass in the 35-test venv run. One new interaction: Phase 3's `record_usage` runs *after* `_invoke_provider`'s quota `complete_attempt` commit — in real mode that commit does not cover the later flush (B1). Carryover evidence items from the Phase-2 gate (one line each): migration-from-empty test — **still open** (new PG test uses the pre-migrated dev DB, no Alembic upgrade; CI explicitly excludes it, `ci.yml:37`); hash-storage read-back assert — **still open** (in-memory `hash != raw` only); CI/fail-on-skip + venv mypy — **partially closed** (workflow exists, pytest-only, PG test excluded, no fail-on-skip guard; `mypy` added to `requirements.txt` but still not installed in the venv); breaker-HTTP/streaming-error tests — **still open** (white-box state assert + success-only stream test). Ruff alembic exclusion — **closed** this pass.

---

## Findings by severity

### Blockers

**[Blocker] B1 — Usage records are flushed but never committed, so budgets never enforce and usage never persists in the running app (plan P3-T1/T2/T5, A2/A3; RL-12).**
`record_usage` does `db.add(record); await db.flush()` (`governance_service.py:114-115`) with no commit; `get_db` yields the session inside `async with` with no commit-on-exit (`db/session.py:28-31`), and `record_usage` is the last DB operation before the response returns (`gateway_service.py:176-189` — the real-mode quota commits happen earlier, inside `_invoke_provider`, before the flush). Session close rolls the insert back: `SUM(total_tokens)` in `check_team_budgets` is therefore always 0 in production and token/INR budgets can never trigger. Tests can't see it: usage test uses a spec'd mock asserting `flush` was awaited (`test_phase3…:217-218` — "persists" in its name is an overclaim), budget tests mock `execute().one()`, and endpoint tests override `get_db` with `lambda: None` (budgets silently skipped). Fix:
```python
# governance_service.py record_usage — commit like quota_service.complete_attempt does
db.add(record)
await db.commit()
return record
```
plus a real-session regression test (record via one session, `SELECT` count/sum via a fresh session — the dev-PG test added last pass is the right harness).

**[Blocker] B2 — Streaming bypasses the entire Phase 3 pipeline: raw PII reaches the provider, and RPM/budgets/usage/cache/schema are unenforced when `stream:true` (plan P3-T3/T9/A2/A4; RL-2).**
`prepare_stream` (`gateway_service.py:200-238`) checks only blocked topics/chaos/breaker/quota, and `api/gateway.py:34-51` passes the **original** payload to the provider stream. Non-streaming redacts (`:151`), rate-limits (`:145`), budget-checks (`:148`), caches, validates and records usage; streaming does none of those (real-call quota reservation from Phase 2 *is* present `:225-237` — that part is fine). Fix: in `prepare_stream`, run `check_and_record` + `check_team_budgets` + `redact_request_pii` (single redacted copy used for selection and streaming), and record usage at stream end from the provider's usage where available (fake-stream adapters already compute a full completion internally) or from chunk accounting.

### Majors

**[Major] M1 — Per-key RPM is wired per-team.** Limiter buckets are keyed by `str(api_key_id or team.id)` (`gateway_service.py:145-147`), but the API layer never supplies `api_key_id` (`api/gateway.py:52-58`) and `get_current_team` returns only `Team` — so every key of a team shares one bucket, labelled per-key in tests (`test_phase3…:114` exercises the limiter directly with `"key-1"`, which the gateway never passes). Fix: have auth return/expose the `APIKey` id (e.g. `request.state.api_key_id`) and pass it through; add a two-keys-same-team endpoint test.

**[Major] M2 — Structured-output repair is dead code, and the validator is a subset.** `validate_or_repair_response` repairs with a fresh `MockProvider` (`guardrails_service.py:111-124`) whose reply is always plain text (`[mock:mock] Repair invalid JSON…`), so `validate_json_response` on the repair *always* fails → every invalid response deterministically 422s; the invalid-twice test monkeypatches the repair to a still-invalid double (`test_phase3…:422-430`) and no repaired-success test exists. Separately the validator checks only top-level `type` + `required` (`:82-94`) — nested schema violations pass. Fix: make the mock repair emit schema-shaped JSON (or have repair return a canned valid-by-construction payload derived from the schema's required fields), and validate with a real JSON-Schema validator (the `jsonschema` package) or document the subset explicitly.

**[Major] M3 — Cache key ignores tools/temperature/`response_format`; near-duplicate prompts collide.** Lookup/store key is (embedding of `role:content` prompt text, `request.model`) only (`semantic_cache.py:46-48,102-104,127-133`; `gateway_service.py:152-155,187-188`): a tool-call response can be served to a tools-less request (and vice versa), `response_format`-constrained requests can receive unconstrained cached text (which then skips schema validation — cache return precedes it, `gateway_service.py:154-155`), and trigram-hashing gives `…order 123` vs `…order 124` very high cosine → wrong-answer serving is likely at the 0.85 default. No test covers either hazard. Fix: include `tools`/`tool_choice`/`response_format`/`temperature` in the cache key (or bypass cache when any are set), and add a near-duplicate-different-entity miss test.

**[Major] M4 — Budget check is check-then-act with no in-flight accounting.** `check_team_budgets` sums committed usage and compares (`governance_service.py:58-80`); nothing reserves/estimates the current request, so N concurrent requests all pass and overshoot, and a single request that crosses the budget is admitted (only the *next* is rejected). After B1's commit fix this becomes the binding correctness limit. Fix (smallest honest): estimate current-request tokens (prompt tokens from the sanitized request) and reject if `used + estimate > budget`; document residual concurrency overshoot, or serialize budget checks per team.

**[Major] M5 — Pipeline ordering deviates from plan §2 and mis-charges.** Order implemented: blocked → **RPM recorded → budget check → redact → cache → provider**. Consequences: budget-rejected requests still consume RPM slots; cache hits still consume RPM and require budget headroom (plan architecture places cache *before* budget/RPM); cache hits return without any usage row. Decide and document: either move cache lookup before RPM/budget (hits free) or keep and amend the design note; at minimum don't record RPM before the budget check that can reject.

**[Major] M6 — PII patterns miss common formats.** Phone regex (`guardrails_service.py:13-15`) requires contiguous-10 or 3-3-4 grouping: `+91 98765 43210` (5-5 split, the common Indian writing) is **not** matched (the passing test uses `+91 9876543210`, `:301`). PAN regex is uppercase-only (`:11`) — lowercase `abcde1234f` passes through. Tool-call `arguments` strings are never redacted (content-only, `:27-33`). All three forward raw identifiers to the provider on the non-stream path too. Fix: add `\d{5}[\s-]\d{5}` phone form, case-insensitive PAN, and redact `tool_calls[].function.arguments` (parse JSON, redact string values, re-serialize).

**[Major] M7 — Governance silently fails open by type-check.** `check_team_budgets` and `record_usage` no-op unless `isinstance(db, AsyncSession)` and IDs are real UUIDs (`governance_service.py:60,96`). In the app the session is genuine, but any miswiring (wrong session type, fake `SimpleNamespace` team as in several tests) silently disables budgets/usage instead of failing loudly — the endpoint tests exploit exactly this (`get_db = lambda: None`). Prefer explicit `db is None` guards with a warning log, and let wrong types raise.

### Minors

- **[Minor] RL-8 `semantic_cache.py:79-83,133`** — per-team entry lists grow unbounded (TTL prune on access only; no max-entries/size cap). Add a per-team cap (e.g. 1,000) with oldest-first eviction.
- **[Minor] `api/gateway.py:61-68`** — cache metrics are global across teams and exposed to any authenticated key under `/v1`; make them per-team (from `team.id`) and/or move off the OpenAI namespace.
- **[Minor] `governance_service.py:17-22,99-100`** — mock-mode cost estimates use real provider rates (providers are *named* gemini/groq in mock mode); label is correct (`is_simulated`) but amounts mislead budget burn-down. Use the mock rate when `LLM_MODE=="mock"`.
- **[Minor] RL-11 `gateway_service.py:246,255,262`** — carried `call_record: object | None` + ignores on the stream path (non-stream path is typed via `RealProviderCall` return at `:207`); unify the type.
- **[Minor] Groq adapter** — stream delta still drops `tool_calls` (`groq.py:156,167`); non-stream empty `choices` returns a vacuous 200 (`:136`, guard exists only in stream `:145-146`); parser still `dict[str, Any]` (`:66-94`).
- **[Minor] Carried minors (unchanged, grep-verified):** routing explicit-model bypasses policy validation (`routing_service.py:43-50`) + static catalog + free-string `Team.routing_policy`; chaos/policy errors are 403 (`gateway_service.py:75`, `routing_service.py:53`); `DATABASE_URL: str` + import-time settings singleton + `.env.example` `DEBUG=true`; dead lookup schema; EX005 log-and-raise ×3 + FN002/FN003 on the now-65-line `chat_completion` (audit.py); masked prefix = first-16-chars + plain SHA-256 (`security.py:7,14`); Float money; content-parts schema gap; per-request `httpx.AsyncClient` ×3; unsanitised `X-Request-ID`; no statement timeout; real-sleep timing in breaker unit test; generic-500 handler still untested.
- **[Nit] `tests/test_phase3_governance_cache_guardrails.py:109-442`** — 16 decorative banner comments (audit CM-8); delete them.

### Clean code — what the Phase 3 code does well

The governance/guardrails/cache split into single-purpose services is clean and testable; redaction-before-provider with a provider-received-prompt assertion is exactly the right test shape; cache is team-partitioned by construction with deep-copy in/out; repair uses a mock-only provider by construction (no real-call path exists to abuse); TTL/threshold are bounded settings. The failures above are wiring/persistence/order issues, not structure.

---

## Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status/log/diff` | HEAD `0fe83fa` (Phase 2 merged, CI present); Phase 3 uncommitted: 6 modified tracked files + 5 untracked (3 services, migration, test file) |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **35 passed, 0 skipped**, 1 warning, exit 0, 1.85s (14 new Phase 3 tests included) |
| `python -m pytest -q` (system Python) | Not re-run this pass (venv authoritative; system env lacks pytest-asyncio — last measurement 11 passed/6 skipped pre-Phase-3) |
| `.venv\Scripts\ruff.exe check app tests` | **All checks passed!** |
| `.venv\Scripts\ruff.exe check .` | **All checks passed!** (alembic excluded via `extend-exclude`, `pyproject.toml:9`) |
| `python -m mypy app` (system, mypy 1.11.0, `[tool.mypy]`+pydantic plugin) | **Success: no issues found in 35 source files** |
| `.venv\Scripts\python.exe -m mypy app` | Not run — mypy still not installed in venv despite being in `requirements.txt` (manifest fixed, env not rebuilt) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **22 minor, 0 blocker/major** (40 files): EX005 ×3, FN003 ×2, FN002 ×1 (65-line `chat_completion`), CM-8 banner comments ×16 in the new test file |
| CI (`.github/workflows/ci.yml:1-37`) | Exists: `pip install -r requirements.txt`, `LLM_MODE=mock`, runs `pytest -v -k "not test_real_team_repository_and_alembic_postgres"` — provisioned env (async tests run), but pytest-only (no ruff/mypy/audit steps) and the real-PG test is excluded (no PG service defined); no fail-on-skip guard |
| `Get-Date` | Not run — shell permission denied; date-level timestamp (2026-12-23, +05:30) |

Mock mode only; 0 real provider calls; `.env` never read.

---

## Must-fix-before-Phase-4 vs can-defer

**Must fix (gate blockers, smallest first):**
1. **B1:** `await db.commit()` in `record_usage` + a real-session regression test (record → fresh-session SELECT). One line + one test.
2. **B2:** apply redact/RPM/budget (+usage on stream end) in `prepare_stream` — share the non-stream pre-flight instead of duplicating a reduced copy; add stream PII/budget tests mirroring the non-stream ones.
3. **M1:** pass the API-key id from auth through to `api_key_id` (per-key RPM + per-key usage); two-keys-one-team endpoint test.
4. **M2:** make repair actually able to succeed (schema-shaped mock repair or `jsonschema`-based validate + constructible repair payload) + repaired-success test; validate nested required/type at minimum.
5. **M3:** include tools/`response_format`/temperature in cache key (or bypass cache when set) + near-duplicate-entity miss test.
6. **M6:** phone 5-5 form + case-insensitive PAN + tool-args redaction + tests per format. (M4/M5/M7 can land with B1/B2 rework: estimate-inclusive budget check, reorder RPM/cache, fail-loud guards.)

**Can defer (minors/nits):** everything in the Minors list above — cache size caps, per-team metrics scoping, mock cost-rate labelling, `object`/`Any` typing polish, Groq stream tool-calls/empty-choices, routing caveats (explicit bypass, catalog measurement, Team enum), 403→400s, `DATABASE_URL` SecretStr/singleton/`.env.example` DEBUG, lookup wire-or-drop, EX005/FN002-3 cleanups, banner comments, masked-prefix/HMAC, Float money, content-parts, shared httpx client, `X-Request-ID` sanitisation, statement timeout, fake-clock breaker test, generic-500 test, plus the carried Phase-2 evidence items (migration-from-empty test, hash-storage read-back, CI fail-on-skip + venv mypy install, breaker-HTTP behavioural asserts) — the migration test becomes the priority of these as Phase 4 adds schema.

---

## Appendix

**Files reviewed:** `tomato_ai_platform_phase_wise_plan.md` (Phase 3 + §1/§4/§6); all five baseline reports in `docs/reviews/`; git log/status/diff vs HEAD `0fe83fa`; `backend/app/services/{gateway_service,governance_service,guardrails_service,semantic_cache,quota_service,resilience,routing_service,authentication,team_service}.py`, `app/api/gateway.py`, `app/core/{config,exceptions}.py`, `app/db/session.py`, `app/models/team.py`, `app/schemas/chat.py` (diff), `app/providers/{factory,gemini,groq,mock}.py` (spot greps); migration `a02e6a1ad9d6`; `tests/test_phase3_governance_cache_guardrails.py` (full) + test inventories; `.github/workflows/ci.yml`, `pyproject.toml`, `requirements.txt`, `.pre-commit-config.yaml` (unchanged this pass). Phases 1–2 acceptance rows were regression-checked via the passing 35-test suite + targeted greps, not re-tabled (counts carried forward above).

Deferred (not audited): Phase 4–6 — not specified / upcoming. (The pre-existing blocked-topic check now lives in `guardrails_service.py` and is audited above for Phase 3 behaviour; no other Phase 4 WIP was found in the Phase 3 diff scope.)

**Carryover Phase-2 gate items (one line each):** migration-from-empty test — still open (dev-DB repo test only, CI-excluded); hash-storage read-back — still open; CI/fail-on-skip + venv mypy — partially closed (workflow exists & provisioned, no fail-on-skip, venv mypy still not installed); breaker-HTTP/streaming-error behavioural tests — still open.

**Unverifiable in this run:** CI actual run results (workflow inspected, not executed); PostgreSQL concurrency behaviour of budget checks under load; whether `complete_attempt` on the request session succeeds after a streamed body in real mode against a real DB; embedding quality beyond the included tests (no semantic ground truth); exact clock time (Get-Date denied); committed state (Phase 3 entirely uncommitted).

### Addendum — 2026-12-23 (+05:30, time unavailable)

Phase 3 verdict summary: the pipeline structure is right (blocked → RPM → budget → redact → cache → provider → validate/repair → record → store) and 35/35 venv tests pass, but two Blockers mean Phase 3 acceptance does not hold in the running app: usage flush-without-commit makes token/INR budgets inert (B1), and `stream:true` bypasses redaction/RPM/budgets/usage entirely (B2). Majors: per-key RPM wired per-team, dead repair + subset validator, cache key blind to tools/params (wrong-answer risk), PII format gaps. Counts: Phase 3 Done 6 / Partial 15 of 21; cumulative Done 20 / Partial 36 / Missing 0 / Untested 3 of 59. Phases 1–2 counts unchanged, no regressions found; ruff/mypy green, audit.py 22 minors (16 banner comments). Carryover Phase-2 evidence items unchanged except ruff-alembic (closed last pass).

**Gate decision: ❌ FAIL — Phase 4 must not start until B1 (commit usage) and B2 (streaming pipeline parity) are fixed and regression-tested; M1–M3/M6 should land with them.**
