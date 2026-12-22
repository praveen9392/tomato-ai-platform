# Re-Review — Tomato AI Platform — Up to Phase 2 (follow-up to 2026-12-22 review)

> **Last updated:** 2026-12-22 12:42:10 +05:30 (IST) — timestamped addendum appended at end of file.

**Verdict (scope):** Re-auditing Phase(s) 1–2 (cumulative, `upto phase2` re-review); Phases 3–6 deferred, not audited. Baseline: `docs/reviews/code-review-2026-12-22-upto-phase2.md` finding IDs B1–B5, Majors (renumbered M1–M13 below in the previous report's findings order), Minors/Nits. Spec unchanged: `tomato_ai_platform_phase_wise_plan.md` Phases 1–2 + §1/§4, `clean-production-python` RL-1…RL-12. Mock mode only; **0 real provider calls made**; `LLM_MODE=real` never set.

**Gate: ❌ FAIL — Phase 3 must not start yet.** The fixes are substantial (quota wired non-streaming, mock factory, real Groq, no real-mode fallback/retries, header keys, bounded config, error handlers, chaos forcing, health-ready/validation/settings/auth tests), but one Blocker remains (real-mode **streaming** bypasses the quota entirely), the circuit breaker resets every request so acceptance A3 still fails integrated, routing policies remain hardcoded names with no data, and several fix paths have no tests (6 async tests were *skipped, not passed*, in this environment — see Tooling).

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 | 3 | 13 | 0 | 3 | 19 | 16% |
| Phase 2 | 2 | 17 | 0 | 0 | 19 | 11% |
| **Total** | **5** | **30** | **0** | **3** | **38** | **13%** |

(previously: Done 1 / Partial 23 / Missing 9 / Untested 5). `Done` = implemented + test evidence executed or directly exercised in this run; async-test-only evidence that was skipped here is credited as Partial with the caveat noted.

**Git state note:** HEAD is `c40e465 feat(phase-1): complete foundation…`; the Phase-2/fix work is uncommitted — 13 tracked files modified (286+/102−) plus untracked `providers/groq.py`, `providers/mock.py`, `services/quota_service.py`, `services/resilience.py`, `tests/test_providers_resilience.py`, `tests/test_security_and_health.py`, lookup model/migration. This re-review audits the disk state, committed or not.

---

## Finding-disposition table

### Blockers

| ID | Previous finding | Status now | Fresh evidence (file:line / test) | Remaining gap |
|---|---|---|---|---|
| B1 | Quota never reserved; Mistral ungated/unquota'd in mock mode; cap unenforced | **Partially fixed — Blocker remains (streaming)** | Non-streaming wired: `services/gateway_service.py:78-97` reserves *before* send, `complete_attempt` success/`http_error` `:96-108`; seed race fixed `services/quota_service.py:25-35` (`pg_insert…on_conflict_do_nothing`) + `FOR UPDATE` `:37`; cap clamped `min(db, settings)` `:43` and `REAL_PROVIDER_CALL_LIMIT=Field(3,ge=0,le=3)` `core/config.py:21` (sync test `test_settings_validation_rejects_invalid_mode_and_unbounded_limit` **passed**); Mistral gated `providers/mistral.py:41-46` **and** removed from factory registry `providers/factory.py:11-14` | **Streaming path has no quota at all:** `api/gateway.py:30-39` → `gateway_service.py:171-187` calls `provider.stream_chat_completion` directly (no db/reserve/complete) — a real-mode streamed request spends attempts uncounted. Also: non-`ProviderError` failures skip `complete_attempt` (`gateway_service.py:99` catches only `ProviderError`) leaving outcome `reserved`; timeouts are recorded as `http_error/504`, not `timeout`; no gateway-level quota test (quota unit test is async and was **skipped** here). |
| B2 | Default mock mode broken; `MockProvider` dead in production | **Partially fixed (code fixed, test missing)** | `providers/factory.py:19-23` returns `MockProvider("gemini",…)`/`MockProvider("groq",…)` in mock mode; `routing_service.py:9` and `gateway_service.py:27` default to factory; eval-providers test now expects `["gemini","groq"]` (`tests/test_gateway.py:164`) and **passed**, exercising the real factory | No no-override default-wiring chat test was added — `test_gateway.py:118-134` still injects `FakeProvider`s and overrides `get_gateway_service`/`get_current_team`, so the exact regression (default wiring → mock response) remains unproven by test. Minor: mock `supported_models` (`mock.py:24`) covers only each default model + `mock-fast/mock-quality`, so explicit `gemini-1.5-pro`/`llama-3.3-70b-versatile` in mock mode fall through to policy default model (response `model` ≠ requested). |
| B3 | Groq adapter is a stub; absent from factory | **Partially fixed** | Real HTTP adapter implemented: `providers/groq.py:106-135` (Bearer header `:121`, timeout `:118`, `Timeout/HTTPStatus/HTTPError → ProviderError … from exc` `:126-134`, tool/usage parsing `:65-104`); gate `:41-49`; registered `factory.py:13`; routing orders reference it `routing_service.py:32-34` | No adapter tests (success/tool/timeout/HTTP-error via fake httpx) — only the pre-existing mock-mode refusal test, async/**skipped** here. Robustness: `_parse_response` tolerates empty `choices` (returns empty-choices response; stream then `response.choices[0]` `groq.py:144` → `IndexError`); stream drops `tool_calls` from the delta (`:145-153`); wrong-code `# type: ignore` comments leave 5 mypy errors in this file (see Tooling/N6). |
| B4 | Automatic real→real fallback (and retries) in real mode | **Fixed** | `gateway_service.py:140-141` re-raises immediately in real mode (after reservation/outcome); streaming is single-provider, no switch (`:171-187`); retries forced 0 at both layers (`gateway_service.py:93`, `resilience.py:72`); config `REAL_PROVIDER_RETRIES=Field(0,ge=0,le=0)` (`config.py:22`) makes >0 unrepresentable; reserve exhaustion re-raises without trying another provider (`gateway_service.py:83-88` outside the send try, caught `:137-141`) | None blocking. (Mock fallback in real mode is simply absent rather than permission-gated — acceptable: plan requires no-auto-real-fallback and never disguising mock as real.) |
| B5 | Gemini key in URL + leakable via chained logs; plain-str secrets; unbounded limit; `DEBUG` default; eval example on | **Fixed** (minors remain, see Minors) | Header auth `providers/gemini.py:125` (`x-goog-api-key`), URL is key-free `:118`; `SecretStr` keys `config.py:24-27` + `get_secret_value()` in gemini/groq/mistral; bounded limit/retries `config.py:21-22`; `DEBUG=False` default `:14`; `.env.example:19` now `EVAL_ENDPOINTS_ENABLED=false`; settings test passed | `DATABASE_URL` still plain `str` (`config.py:16`); `.env.example:3` still says `DEBUG=true` (copying the example re-enables it); import-time singleton `settings=get_settings()` (`config.py:54`) remains. |

### Majors (previous findings order M1–M13)

| ID | Previous finding | Status now | Fresh evidence | Remaining gap |
|---|---|---|---|---|
| M1 | Auth test matrix absent (valid/invalid/revoked/unknown/cross-team, hash-not-raw) | **Partially fixed** | New `tests/test_security_and_health.py:35-58`: hashing deterministic + `hash != raw` (**passed**), valid-key resolves team + unknown-key 401 (async — **skipped** in this env, code present); missing-header test still passes (`test_gateway.py:142-149`) | Revoked-key path never tested distinctly (the fake repo in `:50-52` bypasses `TeamRepository`'s `is_active` filter `team_repository.py:20`); no two-team cross-resolution test despite the test's name; no DB-storage assertion that only the hash is persisted. |
| M2 | `/health/ready`, DB-startup, migration tests absent | **Partially fixed** | Ready success+failure test `test_security_and_health.py:61-83` (**passed**, 200/503 with mock DB); ready probe now bounded `asyncio.wait_for(...,3.0)` `api/health.py:32` and logged `:38` | Still no migration-upgrade or real-PostgreSQL test (grep `alembic` in tests: none); P1-A1 "connects to PostgreSQL" remains unverifiable by test. |
| M3 | Retry/circuit-breaker unwired (P2-T8/A3) | **Partially fixed** | Wired in gateway: breaker check/record `gateway_service.py:67-76,95,100`, `retry_async` call `:91-94`, streaming breaker `:158-168,184-187`; isolated breaker/retry unit test exists (`test_providers_resilience.py:57-85`, async/skipped here) | **Breaker state cannot survive a request:** `api/gateway.py:16` constructs a new `GatewayService()` per request and breakers live on the instance (`gateway_service.py:28-33`), so failure counts reset to zero on every HTTP request — the breaker never opens in production (see N2). No gateway-level breaker/retry integration test. |
| M4 | `retry_async` retries everything, no jitter/deadline, real-mode guard missing | **Fixed** | `resilience.py:72` forces 0 in real mode; `:77` catches only `ProviderError`; `:80-81` exponential backoff + jitter; callers bound attempts (`gateway_service.py:93` max 1 mock / 0 real) | No explicit total-time deadline (bounded implicitly by attempts × provider timeout) — minor only. |
| M5 | Error surface leaks/fragments (validation echo, generic 500, shapes) | **Fixed** (minor remnants) | Validation handler strips `input` `main.py:71-87` — new test `test_security_and_health.py:86-101` asserts secret prompt absent + `request_id` present (**passed**); generic `Exception` handler with single `logger.exception` + request_id `main.py:90-101`; all handlers share `{error,detail,request_id}` shape | Generic-500 handler has no test; `AppBaseException` handler still `logger.warning` without `exc_info` (`main.py:55-59`) so 5xx domain errors lose tracebacks at the boundary (audit LG003 also flags `gateway_service.py:139`, `health.py:38`). Shape is still custom, not OpenAI `{error:{…}}` — consistent internally, acceptable if documented. |
| M6 | Streaming pre-flight / mid-stream provider switch | **Fixed** for its stated scope | `prepare_stream` runs policy/chaos/breaker selection before the response exists (`gateway_service.py:147-169`), called at `api/gateway.py:31-39` before `StreamingResponse`; stream is single-provider (`gateway_service.py:171-187`) | No streaming-blocked-topic test (non-stream 403 test exists). Streaming *quota* absence is tracked under B1, not here. A provider dying mid-stream still truncates after 200 (inherent to SSE; now without corrupt provider-switching). |
| M7 | Routing policies hardcoded fiction; unknown policy silent; stringly policy | **Still open** | Orders unchanged `routing_service.py:31-35` (now effective for gemini/groq since both are registered in both modes — the one incidental improvement); still no cost/latency/quality data on any provider; unknown policy still silently defaults (`:36`); `Team.routing_policy` still free `String(32)` (`models/team.py:25`); grep: no `fastest`/`best_quality` tests anywhere | Entire finding stands. `best_quality` order even names `mistral`, which the factory no longer registers. |
| M8 | Log-and-raise at every layer; no boundary translation | **Partially fixed** | `api/gateway.py` rewritten with no try/log layer (errors reach `main.py` handlers); generic handler logs once (`main.py:93`) | `authentication.py:23-32`, `team_service.py:31-40`, `api/evaluation.py:39-51` unchanged log-and-raise (audit.py EX005 ×3); `gateway_service.py:139` logs `exc.message` then the boundary handler logs again for propagated errors; repository errors still untranslated. |
| M9 | DB calls without explicit timeouts | **Fixed** | `db/session.py:17-18` `pool_timeout=10`, `connect_args={"timeout":5}`; readiness `asyncio.wait_for(...,timeout=3.0)` `api/health.py:32` | No statement-level timeout (minor). |
| M10 | Config unsafe (plain secrets, DEBUG, unbounded limit, import singleton, eval example) | **Partially fixed** | Fixed parts: `SecretStr`, `Field(3,ge=0,le=3)`, `Field(0,ge=0,le=0)`, `DEBUG=False`, eval example `false` — all covered by passing settings test |.apiKey `settings=get_settings()` at import remains (`config.py:54`) — env is frozen at import, which is also why real-mode gateway paths are untestable without reload; `DATABASE_URL` still `str`; `.env.example:3` `DEBUG=true`. |
| M11 | Gemini: `GOOGLE_API_KEY` ignored; unguarded tool-arg `json.loads`; untyped parse | **Fixed** (minor remnants) | Alias resolution `gemini.py:35-38` (`GOOGLE_API_KEY` then `GEMINI_API_KEY`); guarded decode → `ProviderError(400) … from exc` `:67-72` | `_parse_response(data: dict)` still bare (`:142`, same Mistral `:95`); no fake-httpx adapter tests. |
| M12 | Quota-service standalone defects (outcome never completed, DB cap wins, seed race, mock-only test) | **Partially fixed** | `complete_attempt` added + wired (`quota_service.py:66-76`, `gateway_service.py:96-108`); seed race fixed (`pg_insert…on_conflict_do_nothing` `:25-35`); clamp `min(quota.max_attempts, settings…)` `:43` | Timeout outcome collapsed to `http_error` with status 504 (no `timeout` outcome); non-`ProviderError` send failures leave `outcome="reserved"` forever; exhausted-branch unit test is the only quota test and was **skipped** here (async, mocked session, success/increment path untested). Streaming = B1. |
| M13 | Chaos doesn't force failure; `groq`/unknown names no-op | **Fixed** | Forced failure + breaker recording `gateway_service.py:71-76` (non-stream) and `:159-166` (stream pre-flight, real mode raises without spending); unknown names rejected `:47-55`; `groq` registered in both modes (`factory.py:20-23`) so `fail-provider=groq` now works; gemini-chaos fallback test **passed** (`test_gateway.py:193-200`) | Unknown-name rejection raises `PolicyViolationError` (403) — semantically a 400 validation issue (minor); no dedicated groq-chaos/unknown-chaos tests. |

### Minors / Nits from previous report — disposition

| Previous minor | Now |
|---|---|
| Bare `dict` in `_parse_response` (RL-11) | **Still open** — `gemini.py:142`, `mistral.py:95`; Groq improved to `dict[str, object]` (`groq.py:65`) but with wrong-code `# type: ignore`s (mypy errors). |
| `X-Request-ID` unsanitised/unbounded (RL-2/LG-9); `JsonFormatter` drops `extra=` | **Still open** — `main.py:33`, `core/logging.py:20-30` unchanged. (Plus new related bug N5.) |
| Per-request `httpx.AsyncClient` (AS-6) | **Still open** — `gemini.py:122`, `groq.py:118`, `mistral.py` unchanged pattern. |
| Masked prefix = first 16 chars; plain SHA-256 no pepper | **Still open** — `core/security.py:5-14` unchanged (hashing now at least unit-tested). |
| Money as `Float` | **Still open** — `models/team.py:23`. |
| Schema gaps (content-parts, empty messages, dead `FunctionParameters`) | **Still open** — `schemas/chat.py` unchanged. Sub-point `response_model` on streaming endpoint **fixed** (`api/gateway.py:19` now `response_model=None`). |
| Mock envelope nondeterminism; streaming ignores tools/`tool_choice` | **Still open** — `mock.py` unchanged. |
| Breaker half-open unlimited probes; no lock (AS-8) | **Still open** — `resilience.py:46` unchanged; compounded by N2. |
| `time.sleep` in async test (`test_providers_resilience.py:68`) | **Still open** — unchanged; audit.py now flags it BLOCKER ASYNC001 (test code). |
| Manual `dependency_overrides.clear()`, module-level `TestClient` | **Still open** — same pattern in new tests (`test_security_and_health.py:70-83,88-98` clears only on the happy path). |
| `Bearer` scheme case-sensitive | **Still open** — `authentication.py:40` unchanged. |
| Dead lookup schema | **Still open** — lookup model/migration remain unused by app code. |
| Tooling: no mypy config, narrow ruff groups, unpinned deps | **Still open** — `pyproject.toml` unchanged (no `[tool.mypy]`); mypy run today: 9 errors (see Tooling). |
| Nit: Groq `if False: yield` trick | **Fixed** — Groq rewritten. |
| Nit: blanket pylint disable in `usage_record.py:1` | **Still open** — unchanged. |

---

## Updated Phase 1 table (status changes only in **bold**)

| Item | Status | Evidence | Gap / fix |
|---|---|---|---|
| T1 Settings skeleton | ⚠️ Partial | `config.py:19-27` Literal+SecretStr+bounds, `:14` DEBUG False, `.env.example:8-11`; settings test **passed** | Import-time singleton `:54`; `.env.example:3` still `DEBUG=true`; `DATABASE_URL: str`. |
| T2 Async PG + Alembic | 🧪 Untested | `db/session.py:11-25` now with `pool_timeout`/connect timeout; migrations unchanged | Still no migration/real-PG test (M2). |
| **T3 Health endpoints** | **✅ Done** | `api/health.py:16-42`; live+ready tests **passed** (`test_health.py:14-17`, `test_security_and_health.py:61-83`) | Duplicate `import logging`/`logger` (N4, minor). |
| T4 Models | 🧪 Untested | unchanged | Unchanged (stringly policy, Float money). |
| T5 Secure generation | ✅ Done | `security.py:10-15` + hashing test passed | — |
| T6 Hash-only + prefix | ⚠️ Partial | `security.py:5-14`; hash≠raw test passed | No HMAC pepper; prefix form; DB storage untested. |
| T7 Bearer auth | ⚠️ Partial | `authentication.py:15-45`; valid/unknown test exists (async, skipped here) | Revoked/cross-team-at-repo untested; case-sensitive scheme. |
| T8 OpenAI schemas | ⚠️ Partial | `schemas/chat.py` unchanged | Content-parts/empty-messages gaps remain. |
| **T9 Mock chat completions** | **⚠️ Partial** (was ❌) | Route `api/gateway.py:19-46`; factory mocks `factory.py:19-23`; fake-gateway tests passed | No no-override default-wiring test (B2). |
| T10 Eval hooks | ⚠️ Partial | `api/evaluation.py:22-59`; providers test passed with `["gemini","groq"]`; example flag now false | Persistence still fake-only; gate reads import-time settings. |
| **T11 Provider names == chaos names** | **✅ Done** | Factory names `gemini/groq` both modes; chaos validated against them `gateway_service.py:47-55`; eval test passed | Dedicated groq-chaos test absent (minor). |
| T12 `model:"auto"` | ⚠️ Partial | `schemas/chat.py:57`, `routing_service.py:31-36`, `gateway_service.py:122` | Policy still hardcoded/unvalidated (M7). |
| T13 Tests | ⚠️ Partial | 16 tests collected now; sync pass evidence in Tooling | Async tests skipped in this env; matrix gaps in M1/M2. |
| A1 Starts + connects PG | 🧪 Untested | Engine `db/session.py:11-19` (lazy) | No real-PG evidence. |
| A2 Eval team+key | ⚠️ Partial | `api/evaluation.py:32-42`, repo commit path | Fake-session assertions only. |
| **A3 Valid/invalid/revoked/unknown** | **⚠️ Partial** (was 🧪) | Valid+unknown test code `test_security_and_health.py:44-58` (skipped here); repo filter `team_repository.py:20` | Revoked distinct path untested. |
| **A4 Bearer → mock response** | **⚠️ Partial** (was ❌) | Default factory now mocks; gateway logic tests passed with fakes | No end-to-end default-wiring test. |
| **A5 Zero provider calls** | **⚠️ Partial** (was ❌) | All real adapters gated incl. Mistral; factory mock-only in mock mode | No test asserts factory mode/no-network. |
| **A6 Team from key** | **⚠️ Partial** (was 🧪) | Valid-key resolution test code present; no client team field in schema | Two-team isolation test still absent. |

Phase 1 recount: **Done 3 (T3, T5, T11) / Partial 13 / Missing 0 / Untested 3 (T2, T4, A1)** = 19.

## Updated Phase 2 table

| Item | Status | Evidence | Gap / fix |
|---|---|---|---|
| T1 Provider interface | ⚠️ Partial | `providers/base.py:7-28`; Groq now conforms | Streaming usage absent; tool contract implicit. |
| T2 MockProvider | ⚠️ Partial | `mock.py:18-133`, now factory-wired `factory.py:20-23` | Envelope nondeterminism; streaming ignores tools. |
| **T3 Gemini+Groq adapters** | **⚠️ Partial** (was ❌) | Gemini `gemini.py:32-226` (header key, alias, guarded decode); Groq `groq.py:21-155` real HTTP | No adapter tests; Groq parse/stream robustness + mypy (B3/N6). |
| **T4 Real inert unless both gates** | **⚠️ Partial** (was ⚠️🔒) | Gates: `gemini.py:43-51`, `groq.py:41-49`, `mistral.py:41-49`; factory mode split | Gemini/Mistral gate tests absent (Groq's is async/skipped here). |
| T5 Routing policies | ⚠️ Partial | `routing_service.py:16-45` (orders now effective) | No data behind orders; unknown-policy silent default (M7). |
| T6 `auto` via team policy | ⚠️ Partial | `gateway_service.py:122` passes `team.routing_policy` | Unvalidated string policy; no fastest/best_quality tests. |
| **T7 Fallback** | ⚠️ Partial | Non-stream mock fallback `gateway_service.py:127-145`; real-mode stop `:140-141` | Non-`ProviderError` adapter bugs escape loop (e.g. Groq empty-choices `IndexError` in stream); streaming has no fallback by design. |
| **T8 Retry + breaker** | **⚠️ Partial** (was ❌) | Wired `gateway_service.py:67-108`, `resilience.py:62-82` (narrow+jitter+real-0) | Breaker per-request lifetime (N2/M3) — cross-request opening impossible. |
| **T9 Chaos header** | **✅ Done** | Parse `routing_service.py:48-57`; validate+force+record `gateway_service.py:47-76,147-169`; chaos test passed | Groq-specific + unknown-name tests absent (minor). |
| T10 SSE streaming | ⚠️ Partial | Pre-flight `prepare_stream`; single-provider stream; tests passed (fakes) | Real adapters still fake-stream whole completions; **streaming quota missing (B1)**. |
| T11 Tool normalization | ⚠️ Partial | Mock/gemini/groq parse paths; gateway tool test passed | No adapter contract tests; Mock streaming tools ignored. |
| T12 Request IDs + structured errors | ⚠️ Partial | `main.py:27-101` handlers + middleware; validation test passed | `request.state.request_id` never set (N5); unsanitised header; generic-500 untested. |
| **A1 Mock tests all policies** | **⚠️ Partial** (was ❌) | Mock factory works; cheapest tested | `fastest`/`best_quality` untested. |
| A2 Simulate 429/5xx/timeout/conn | ⚠️ Partial | `mock.py:27-35` direct unit test (async, skipped here) | Modes unreachable via HTTP/chaos (chaos forces generic 503). |
| **A3 Breaker opens/closes** | **⚠️ Partial** (was ❌) | Isolated unit test exists; gateway wiring present | Per-request breaker reset defeats it integrated (N2). |
| **A4 Chaos → mock fallback** | **✅ Done** | `test_gateway.py:193-200` **passed** (forced failure → fallback); default factory now real mocks named gemini/groq | Groq-name chaos untested specifically. |
| A5 Streaming+tool tests pass | ⚠️ Partial | Sync gateway streaming/tool tests passed | MockProvider unit tests skipped in this env; default wiring untested. |
| **A6 Gemini/Groq only when enabled** | **⚠️ Partial** (was ❌) | All gates present; Mistral unreachable via factory | Gate tests missing for Gemini/Mistral. |
| **A7 Quota blocks fourth attempt** | **⚠️ Partial** (was ❌) | Reserve/clamp/complete wired non-streaming; exhausted unit test exists (async/skipped) | **Streaming bypasses quota (B1)**; no gateway-integration or PG test. |

Phase 2 recount: **Done 2 (T9, A4) / Partial 17 / Missing 0 / Untested 0** = 19.

---

## New findings introduced by the fixes

**[Blocker] B1-R (RL-4/plan §1.3) `services/gateway_service.py:171-187`, `api/gateway.py:30-39` — streaming is a quota-free real-call path.** `prepare_stream` selects a real provider in real mode, then `stream_chat_completion` invokes it with no reservation, no completion, and not even a DB session parameter. Gemini/Groq `stream_*` internally call their non-streaming `chat_completion`, so the spend is real but invisible to the ledger — the cap-3 guarantee fails for `stream:true`. Fix: thread `db`+`request_id` into `prepare_stream`/`stream_chat_completion`, reserve in pre-flight (chaos/policy failures must not reserve), complete on clean stream end, and in real mode make no provider switch (already true).

**[Major] RL-12/RS-5 `api/gateway.py:14-16` + `services/gateway_service.py:28-33` — circuit breakers are request-scoped and therefore inert.** `get_gateway_service()` returns a fresh `GatewayService` (fresh `_breakers` dict, fresh `RoutingService`/providers) on every request, so `record_failure()` counts never accumulate across requests and the breaker can never open in production; within one request it is consulted once per candidate and cannot matter. Fix: hold breakers (and ideally one `GatewayService`/routing instance) in `app.state` created in lifespan; add a cross-request integration test (3 failing requests → 4th short-circuits with 503 → recovers after `recovery_seconds`).

**[Major] RL-11/TY-7 `providers/groq.py:68,96,100-102` — new Groq parser defeats the type checker.** `# type: ignore[arg-type]`/`[call-overload]` comments carry wrong codes (mypy: "Error code … not covered"), `choice` needs annotation, `data.get` results are `object`. `python -m mypy app` fails with 5 Groq errors (plus pre-existing factory/config ones — no mypy config/plugin, see Tooling). Fix the payload types (`TypedDict`/Pydantic for provider JSON) instead of weakening ignores; add the missing pydantic mypy plugin config.

**[Major] RL-12 — the suite reports green while skipping every async test in this environment.** `pytest -q` here: **10 passed, 6 skipped** — `pytest-asyncio` is not installed in the available Python (requirements.txt lists it, the env lacks it), so `asyncio_mode=auto` is an unknown option and all 6 async tests (mock provider, breaker/retry, Groq gate, quota, auth valid/invalid) were silently skipped with `PytestUnhandledCoroutineWarning`. Any future "tests pass" claim from this env is unfounded for async paths. Fix the dev env/CI pinning (install requirements), and treat skipped-async as failure (`--strict-config`/fail-on-skip in CI).

**[Minor] RL-2/LG `app/api/health.py:1,4,12,25` — duplicate `import logging` and duplicate `logger = …` introduced by the ready-probe fix** (ruff F811 once ruff is runnable). Remove the second import/assignment block; also `:38 logger.warning("… %s", exc)` drops the traceback (audit LG003 Major) — use `logger.warning(..., exc_info=exc)` or `logger.exception` in the except block.

**[Minor] `app/api/gateway.py:29` — `request.state.request_id` is read but never written.** Middleware sets only the `request_id_var` contextvar + response header (`main.py:33-46`); the gateway therefore always generates a fresh uuid (`gateway_service.py:121`), so quota-ledger `request_id` ≠ log/header `X-Request-ID`. Set `request.state.request_id = req_id` in the middleware (or read the contextvar) and assert equality in a test.

**[Minor] `services/gateway_service.py:139` (audit LG003 Major) — failure log drops the cause chain** (`logger.warning("Provider %s failed: %s", …, exc.message)`); with keys now header-based the old leak rationale is gone — log `exc_info=exc` once at this fallback decision point (and remove the duplicate boundary log for the final propagated error, cf. M8 remaining).

**[Minor] `providers/factory.py:20-23` + `providers/mock.py:24` — mock-mode explicit-model coverage regressed.** `MockProvider.supported_models` is `(default_model, "mock-fast", "mock-quality")`, so in mock mode `model="gemini-1.5-pro"` or `"llama-3.3-70b-versatile"` silently routes by policy to a default-model mock instead of honouring the explicit selection. Give the mock instances the real adapters' `supported_models` (or accept any known model name in mock mode and echo it).

**[Minor] `services/gateway_service.py:52-54` — unknown chaos provider raises `PolicyViolationError` (403).** It's a malformed-request problem (400/422); also the message echoes the supplied name (bounded by header parsing — acceptable, but prefer a generic validation error).

**[Minor] `providers/groq.py:137-155` — Groq streaming shape.** Single chunk carries content *and* `finish_reason:"stop"` together (OpenAI streams content chunks with `finish_reason:null`, then a final chunk), drops `tool_calls`, and raises `IndexError` if `choices` is empty (`:144`). Emit role/content/final chunks like Mock/Gemini and guard empty choices with `ProviderError(502)`.

---

## Tooling evidence (exact, this run; mock mode; system Python `C:\Python312`)

| Command | Result |
|---|---|
| `git status/diff/log` | HEAD `c40e465`; 13 tracked files modified (286+/102−); Phase-2 fix files partly **untracked** (listed in Verdict) — disk state audited |
| `python -m pytest -q` (in `backend/`) | **10 passed, 6 skipped**, 13 warnings, exit 0, 1.20s. Skipped = all 6 async tests (5× `test_providers_resilience.py`, 1× `test_authenticate_api_key_valid_and_invalid`) because `pytest-asyncio` is **not installed** in this env (`asyncio_mode` unknown-option warning). Passing sync tests include the new settings/hashing/health-ready/validation tests and all of `test_gateway.py`/`test_health.py`. |
| `ruff check .` / `python -m ruff check .` | **Not run — ruff not installed** (`CommandNotFoundException` / `No module named ruff`); requirements.txt lists `ruff>=0.7.0` but the env lacks it. (Statically certain ruff would flag: `health.py` F811 duplicate import/logger.) |
| `python -m mypy app` (mypy 1.11.0 present, **not configured** — no `[tool.mypy]` in `pyproject.toml`) | **FAIL — 9 errors in 3 files**: `config.py:51` ×3 call-arg (no pydantic plugin), `groq.py:68,96,100,101,102` (var-annotated/call-overload/attr-defined; ignore codes don't cover them), `factory.py:12` dict-item (`type[GeminiProvider]` vs `type[LLMProvider]` Protocol). |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` (repo root) | **FAIL — 36 files: 1 blocker, 2 major, 4 minor.** Blocker: `test_providers_resilience.py:68` ASYNC001 `time.sleep` in async def (RL-7, pre-existing minor). Majors: `api/health.py:38` LG003, `services/gateway_service.py:139` LG003 (logging exception text). Minors: EX005 log-and-raise ×3 (`evaluation.py:46`, `authentication.py:30`, `team_service.py:38`), FN003 `api/gateway.py:20` 6 params. |

Later shell attempts in this session were intermittently permission-denied (e.g. an inline default-wiring snippet and `python --version` retries failed with `Permission denied: shell`); no additional results are claimed from those. No real provider was contacted; `.env` was not read or modified.

---

## Remaining must-fix-before-Phase-3 vs can-defer

**Must fix (gate blockers / acceptance failures, smallest first):**
1. **B1-R streaming quota** — reserve/complete around streamed real calls (or refuse streaming in real mode until wired). (B1 even though new path.)
2. **N2 breaker lifetime** — move breakers/gateway instance to `app.state`; add cross-request open/recover integration test. (M3/A3.)
3. **Default-wiring test** — one no-override mock-mode chat+stream+chaos test through the real factory. (B2/A4.)
4. **M7 routing data** — provider catalog with cost/latency/quality + validated policy (enum at team layer) + tests for all three policies and unknown-policy rejection. (M7/T5/T6/A1.)
5. **M1 revoked/cross-team tests** — repository-level (real `TeamRepository` against a test session), incl. hash-only storage assertion. (M1/A3/A6.)
6. **Env/tooling honesty** — install pinned dev deps in CI so async tests actually run; fail on skip; add mypy config (pydantic plugin) and fix Groq/factory type errors; run ruff (fix `health.py` F811). (N3/N6/Tooling minor.)
7. **M2 migration test** — one alembic-upgrade-against-Postgres (testcontainer or CI service) smoke test. (M2/A1.)
8. Small: `request.state.request_id` set in middleware (N5); audit LG003 fixes (`health.py:38`, `gateway_service.py:139`); mock explicit-model coverage (N8/factory minor).

**Can defer (within Phases 1–2, non-blocking):** Groq/Gemini fake-httpx adapter test suites + parse hardening beyond crash-guards (B3/M11 minors — implement empty-choices guard with #8), log-once cleanup in auth/team/eval services (M8 remainder), shared `httpx.AsyncClient` (AS-6), HMAC pepper + masked-prefix format (T6), `Decimal` money (T4), content-parts schema (T8), X-Request-ID sanitisation + `JsonFormatter` extra-fields (logging minors), statement-timeout (M9 remainder), `DATABASE_URL` as `SecretStr` + `.env.example DEBUG=false` + settings-singleton refactor (M10 remainder), lookup-tables wire-or-drop, timeout-outcome fidelity in ledger (M12 remainder), chaos-unknown 403→400 (N9), fully incremental real-adapter streaming (T10 remainder).

---

## Appendix

**Files reviewed (current disk):** previous report `docs/reviews/code-review-2026-12-22-upto-phase2.md`; `backend/.env.example`, `backend/pyproject.toml`; `backend/app/main.py`, `api/{gateway,health,evaluation}.py`, `core/{config,security,logging}.py` (logging/security unchanged), `db/session.py`, `models/team.py` (+ `__init__` diff), `providers/{factory,gemini,groq,mistral,mock,base}.py`, `services/{gateway_service,routing_service,quota_service,resilience,authentication,team_service}.py`, `repositories/team_repository.py` (via grep/diff context); `backend/tests/{test_gateway,test_health,test_providers_resilience,test_security_and_health}.py`; git status/diff against HEAD `c40e465`.

Deferred (not audited): Phase 3–6 — not specified / upcoming. (No Phase 3–6 fix was needed for any Phase 1–2 finding; the blocked-topic check touched by the gateway rewrite remains incidental Phase-3 WIP, assessed only for its Phase-2 streaming-timing interaction in M6/N1.)

**Unverifiable in this run:** whether the 6 skipped async tests pass under a correctly provisioned env (pytest-asyncio absent here — code inspected, not executed); ruff results (not installed; audit.py + mypy used instead); live PostgreSQL behaviour of `reserve_real_provider_attempt` under real concurrency, Alembic upgrades, and any already-spent real-call count in the existing DB (`.env`/DB not read or contacted; `LLM_MODE` in the local `.env` unknown — tests passed with mock-factory behaviour, indicating mock mode was effective); committed state of the fixes (several fix files are untracked); deployed behaviour.

**Gate decision: ❌ FAIL — Phase 3 must not start until at least B1-R (streaming quota), N2 (breaker lifetime), M7 (data-backed routing), and the must-fix test/tooling items above are closed and re-verified.**

---

## Timestamped addendum (appended on request)

- **Timestamp:** 2026-12-22 12:42:10 +05:30 (IST)
- **Event:** Re-review of Phase 1–2 fixes completed and appended to this report file (`docs/reviews/code-review-2026-12-22-upto-phase2-rereview.md`); previous report (`code-review-2026-12-22-upto-phase2.md`) left unchanged.
- **Gate at this timestamp:** ❌ FAIL — Phase 3 must not start yet.
- **Counts (Phases 1–2 only):** Done 5, Partial 30, Missing 0, Untested 3 (denominator 38) — previously Done 1, Partial 23, Missing 9, Untested 5.
- **Fixed since first review:** B4 (no real→real fallback / retries in real mode), B5 (Gemini key via header, `SecretStr`, bounded limits), M4, M5, M9, M13, M6 (streaming scope), M11.
- **Still blocking at this timestamp:** B1-R streaming quota bypass (`services/gateway_service.py:171-187`), N2 circuit-breaker per-request lifetime (`api/gateway.py:16`), M7 hardcoded routing policies (`services/routing_service.py:31-35`), missing default-wiring / revoked-key / cross-team / real-Postgres tests, and tooling gaps (6 async tests skipped — `pytest-asyncio` absent; mypy 9 errors; `audit.py` 1 blocker / 2 majors).
- **Tooling at this timestamp:** `pytest -q` in `backend/` = 10 passed, 6 skipped; `ruff` not installed (not run); `mypy app` = FAIL (9 errors, unconfigured); skill `audit.py` = FAIL (1 blocker, 2 majors, 4 minors). Mock mode only; 0 real provider calls.
