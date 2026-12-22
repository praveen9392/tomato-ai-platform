> Last updated: 2026-12-22 (+05:30)

# Re-Review 2 — Tomato AI Platform — Up to Phase 2 (third pass)

**Scope:** Cumulative Phases 1–2 only, re-audited on current disk state. Baselines: `docs/reviews/code-review-2026-12-22-upto-phase2.md` (B1–B5/Majors/Minors) and `docs/reviews/code-review-2026-12-22-upto-phase2-rereview.md` (dispositions + B1-R, N2–N9, tooling). Spec: `tomato_ai_platform_phase_wise_plan.md` Phases 1–2 + §1/§4; `clean-production-python` RL-1…RL-12. Mock mode only; **0 real provider calls**; `LLM_MODE=real` never set; `.env` never read.

**Gate: ❌ FAIL — Phase 3 must not start yet (narrowly).** No Blocker remains in code: streaming quota is wired, the breaker is now app-scoped, routing has a catalog + validation + tests, and the default-wiring regression is proven by a passing test. The gate still fails on *acceptance-evidence* grounds: the 6 async tests were again **skipped, not passed**, in this environment (pytest-asyncio absent from the available Python), revoked-key/cross-team/repository and Alembic/Postgres tests are still absent, there is no cross-request breaker or streaming-quota integration test, and mypy still fails (5 errors, no config) with ruff unavailable. All remaining must-fixes are small (see §5).

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 | 5 | 14 | 0 | 0 | 19 | 26% |
| **Total** | **10** | **25** | **0** | **3** | **38** | **26%** |

Comparison: first review Done 1 / Partial 23 / Missing 9 / Untested 5 → rereview Done 5 / Partial 30 / Missing 0 / Untested 3 → **now Done 10 / Partial 25 / Missing 0 / Untested 3**. `Done` = implemented + executed test evidence in this run (sync tests) or directly exercised code paths; async-only evidence that was skipped here stays Partial.

**Git state:** HEAD unchanged `c40e465 feat(phase-1): complete foundation, auth, models, and config`. All Phase-2/fix work remains **uncommitted**: 13 tracked files modified (361+/121− vs HEAD) plus untracked `providers/groq.py`, `providers/mock.py`, `services/quota_service.py`, `services/resilience.py`, `tests/test_providers_resilience.py`, `tests/test_security_and_health.py`, lookup model/migration, `docs/`. This audit is of disk state.

---

## 1. Disposition of remaining items from rereview

| ID | Finding | Status now | Fresh evidence (file:line / test) | Remaining gap |
|---|---|---|---|---|
| B1-R | Streaming real calls bypass quota | **Fixed (core)** | `services/gateway_service.py:148-186` `prepare_stream` is now async, reserves via `reserve_real_provider_attempt` `:179-184` *before* returning the provider (real mode, after chaos/breaker checks), returns `(provider, model, call_record)`; `stream_chat_completion:202-212` completes `success`/`http_error`; `api/gateway.py:35-50` threads `db`+`request_id`+`call_record`; chaos-in-real and quota-exhausted raise pre-send (`gateway_service.py:165-169`, reserve `:44-48` of quota_service) with no fallback | Ledger fidelity only (→M12): non-`ProviderError` failures never complete (both paths catch only `ProviderError`, `gateway_service.py:100,204`), timeouts recorded as `http_error`+504 not `timeout`; no streaming-quota test exists (grep `prepare_stream` in tests: none). `call_record: object \| None` + `# type: ignore` (`:155,194,203,209`) — RL-11 minor (new N-C). |
| N2 | Breaker request-scoped, inert | **Partially fixed** | `api/gateway.py:14-20` `get_gateway_service` stores one `GatewayService` in `app.state` and reuses it (breakers `gateway_service.py:28-33` now persist across requests); lazy creation, not lifespan | **No cross-request open/recover integration test** (grep `app.state` in tests: only the default-wiring test resetting it to `None`, `test_security_and_health.py:116`); isolated breaker unit test is async and was **skipped** here. Lazy init without a lock can create two instances under concurrent first requests (minor, N-B). |
| M7 | Routing policies hardcoded, no data, unvalidated, untested | **Fixed\*** | Catalog `routing_service.py:17-21` (`ProviderMetrics` cost/latency/quality), policy sort `:55-66`, `VALID_POLICIES` frozenset + rejection `:23,52-53`; sync test asserts cheapest→groq, fastest→groq, best_quality→gemini, unknown→`PolicyViolationError` (`test_security_and_health.py:110-114`) — **passed** | \*Caveats (minors): metrics are static asserted constants, per-provider (not per-model), unmeasured; cheapest and fastest coincide (groq wins both, catalog `:18-19`) so the test can't distinguish those two policies; `Team.routing_policy` column still free `String(32)` (`models/team.py:25`) — validation is at use-time; explicit-model path bypasses policy validation entirely (`routing_service.py:43-50` returns before `:52`). |
| B2 | Default mock wiring unproven by test | **Fixed\*** | New `test_default_wiring_mock_mode_and_routing_policies` (`test_security_and_health.py:104-129`): overrides **only** `get_current_team`, uses real `GatewayService`/`RoutingService`/factory, asserts 200 + `[mock:gemini]` content + `X-Request-ID` echo — **passed** (the 11th passing test). Explicit-model mock coverage fixed in code: `factory.py:19,24` passes real `supported_models`, `mock.py:25,29-33` accepts them | \*Test docstring claims "stream, chaos" (`:105`) but the body covers only non-streaming auto chat (file ends `:129`) — default-wiring stream/chaos still untested (minor, N-F); no explicit-model (`gemini-1.5-pro`/`llama-3.3-70b-versatile`) default-wiring assertion, though factory code now covers it. |
| M1 | Auth matrix: revoked, cross-team, hash-only storage | **Still open** | Hashing test passes (`:35-41`); valid+unknown async test code present (`:44-58`, **skipped** here); missing-header test passes | Revoked-key distinct path still untested — docstring claims it (`:46`) but body tests only unknown (`:58`), and `FakeRepo` (`:50-52`) bypasses `TeamRepository`'s `is_active` filter. No two-team cross-resolution test. No assertion that the DB stores hash-only (repository never exercised). |
| M2 | DB/migration acceptance | **Partially fixed** | `/health/ready` success+failure test passes (`test_security_and_health.py:61-83`); probe bounded + `exc_info` (`api/health.py:27,33`) | **No Alembic/real-Postgres test exists** (grep `alembic` in tests: none). P1-A1 remains unverifiable by test. |
| Tooling-1 | pytest-asyncio not installed → async tests silently skipped | **Still open (this env)** | `python -m pytest -q`: **11 passed, 6 skipped**, exit 0 — same 6 async tests skipped (`PytestUnhandledCoroutineWarning`, `asyncio_mode` unknown-option warning). `importlib.find_spec('pytest_asyncio')` → absent in `C:\Python312` (requirements.txt lists it; a provisioned venv/CI presumably has it — unverifiable here) | Skipped ≠ passed: mock-provider, breaker/retry, Groq-gate, quota-exhausted, and auth valid/invalid tests remain *unexecuted* in this environment. Fix is env provisioning + fail-on-skip in CI. |
| Tooling-2 | ruff unavailable; mypy unconfigured/failing | **Partially fixed** | mypy errors **9 → 5** (`python -m mypy app`, exit 1): Groq errors gone; remaining `config.py:49` ×3 call-arg (no pydantic plugin), `resilience.py:62` PEP 695, `factory.py:27` list-item. `pyproject.toml` unchanged — still no `[tool.mypy]`. Ruff: still **not installed** (`python -m ruff` → `No module named ruff`) | Add `[tool.mypy]` (pydantic plugin) and fix the 5 errors (N-A snippet); install/run ruff — statically, current code should pass F (health dup removed) but that is unproven here. audit.py: see Tooling evidence. |
| Small-1 | `request.state.request_id` never set | **Fixed** | `main.py:34` sets `request.state.request_id = req_id`; `api/gateway.py:33` reads it and passes to gateway/quota (`:40,57`); default-wiring test asserts header echo (`test_security_and_health.py:123,128`, passed) | No test asserts ledger `request_id` == header (only observable in real mode) — code path is direct, minor only. |
| Small-2 | `health.py` duplicate import/logger (F811) + traceback-less log | **Fixed** | Single `import logging`/`logger` (`api/health.py:1-11`); `logger.warning(..., exc_info=exc)` `:33`; audit.py clean on this file | — |
| Small-3 | Mock explicit-model coverage | **Fixed** | `factory.py:16-25` passes `GeminiProvider/GroqProvider.supported_models`; `mock.py:21-33` accepts/stores them | No explicit-model default-wiring test (minor, under B2). |
| Small-4 | Groq empty-choices `IndexError`; stream chunk shape; tool_calls dropped | **Partially fixed** | Stream guard `groq.py:145-146` (`ProviderError 502` on empty choices); chunk shape fixed `:148-170` (content chunk `finish_reason:None`, then done chunk, then `[DONE]`) | Stream delta still drops `tool_calls` (`:156` content-only, done delta `{}` `:167`); non-streaming empty `choices` still returns a 200 empty-choices response (`:136`→`_parse_response`, no guard). |
| Small-5 | Chaos unknown-name error code (403) | **Still open** | `gateway_service.py:52` still `PolicyViolationError` (403) for unknown chaos provider; same for unknown routing policy (`routing_service.py:53`) | Use a 400-class validation error; minor. |
| M10-rem | `DATABASE_URL` SecretStr; `.env.example` DEBUG; settings singleton | **Still open** | `config.py:16` still `DATABASE_URL: str`; `:52` still `settings = get_settings()` at import; `.env.example:3` still `DEBUG=true` (code default `False` `:14` fixed last round) | All three remainders unchanged. The frozen singleton is also why real-mode gateway paths remain untestable without module reload. |
| Lookup | Dead lookup tables wire-or-drop | **Still open** | Grep `lookup` in `backend/app`: only `models/lookup.py` + `models/__init__.py` — nothing reads/writes them; migration `974ce1b42630` still adds the tables | Either use them (breaker states) or drop model+migration; dead schema minor. |
| LG003 | `gateway_service.py:139` exception-text logging | **Fixed** | `logger.warning("Provider %s failed: %s", provider.name, exc.message, exc_info=exc)` (`gateway_service.py:140`); audit.py no longer flags it | — |
| ASYNC001 | `time.sleep` in async test | **Fixed** | `await asyncio.sleep(0.1)` (`test_providers_resilience.py:68`); audit.py blocker gone | Test still timing-sensitive (0.05 recovery vs 0.1 sleep) — minor flake risk. |

### Regression check — previously Fixed items

| ID | Item | Now | Evidence |
|---|---|---|---|
| B4 | No real→real fallback / real retries=0 | ✅ No regression | Real-mode re-raise `gateway_service.py:141-142`; prepare-stream real chaos raises pre-reserve `:165-169`; retries 0 (`:94`, `resilience.py:72`); config `Field(0,ge=0,le=0)` (`config.py:22`) |
| B5/M11 | Gemini header key, `GOOGLE_API_KEY` alias, guarded tool-arg decode, `SecretStr` | ✅ No regression | `gemini.py:35-38,67-72,125` verified current; `config.py:24-27` SecretStr |
| M4 | `retry_async` narrow to `ProviderError` + jitter + real-0 | ✅ Behaviour intact | `resilience.py:72-82` (but see N-A: PEP 695 syntax is a mypy-only regression) |
| M5 | Validation no-echo + generic 500 + one shape | ✅ No regression | `main.py:72-102` intact; validation test passed this run |
| M6 | Streaming pre-flight before 200, no mid-stream switch | ✅ Improved | `prepare_stream` before `StreamingResponse` (`api/gateway.py:34-51`); single-provider stream |
| M9 | DB timeouts | ✅ No regression | `db/session.py:17-18` `pool_timeout=10`, connect timeout 5 (grep-verified) |
| M13 | Chaos forces failure, names validated | ✅ No regression | `gateway_service.py:47-76,159-170` both paths record failure and raise/skip correctly |
| B1 (non-stream) | Reserve-before-send + complete + clamp + seed race | ✅ No regression | `gateway_service.py:76-109`, `quota_service.py:25-48,66-76` unchanged |
| B3 | Groq real adapter gated | ✅ Improved | Empty-choices guard + stream shape fixed (Small-4); types now mypy-clean |
| RL scan | `print(`/bare `except:`/`TODO`/`os.environ`/`time.sleep` in `backend/app` | ✅ Clean | Grep: no matches in app; tests use `await asyncio.sleep` |

---

## 2. Updated counts — rows that changed

**Phase 1** (was Done 3 / Partial 13 / Untested 3): T9 mock chat ❌→✅ Done (default-wiring test passed), A4 Bearer→mock ❌/⚠️→✅ Done (same test, no-override). All else unchanged: **Done 5 / Partial 11 / Missing 0 / Untested 3** (T2, T4, A1 still 🧪 — no migration/real-PG test).

**Phase 2** (was Done 2 / Partial 17): T5 routing ⚠️→✅ (catalog+validation+all-policy tests passed), T6 auto-via-policy ⚠️→✅ (best_quality team → gemini mock end-to-end in default-wiring test), A1 mock-policies ⚠️→✅ (all three policies tested sync). T9/A4 remain ✅. All else unchanged: **Done 5 / Partial 14 / Missing 0 / Untested 0**.

**Total: Done 10 / Partial 25 / Missing 0 / Untested 3 of 38 (26% Done)** — every remaining Partial is a test-evidence or minor-fidelity gap, not a missing feature; every Phase-1/2 acceptance row is now at least Partially implemented in code.

---

## 3. New findings from this round's fixes

**[Major] Tooling/RL-11 — `app/services/resilience.py:62` PEP 695 generic syntax breaks mypy; `app/core/config.py:49` Settings() call-arg errors persist (no mypy config).** `async def retry_async[T](…)` (with the now-unused `TypeVar T` at `:10`) errors under mypy 1.11 without `--enable-incomplete-feature=NewGenericSyntax`, and there is still no `[tool.mypy]`/pydantic plugin in `pyproject.toml`. Runtime (py312) is unaffected. Fix:
```python
# resilience.py — revert to TypeVar style (mypy-clean on 1.11 without extra config)
async def retry_async(operation: Callable[[], Awaitable[T]], *, max_retries: int = 2, base_delay: float = 0.01) -> T: ...
```
```toml
# pyproject.toml
[tool.mypy]
python_version = "3.12"
plugins = ["pydantic.mypy"]
enable_incomplete_feature = ["NewGenericSyntax"]  # only if PEP 695 is kept
```
Also annotate `GeminiProvider.supported_models: tuple[str, ...]` (`gemini.py:29`, cf. Groq `:27`) to clear `factory.py:27` list-item.

**[Minor] `app/api/gateway.py:14-20` — lazy `app.state` singleton creation is racy and test-polluting.** The sync dependency creates-and-stores without a lock; concurrent first requests can each build a `GatewayService` (one orphaned, breaker state split). The default-wiring test also leaves a shared instance in `app.state` (`test_security_and_health.py:116` sets it `None` pre-test; the created instance persists for later tests — order coupling). Prefer lifespan init in `main.py` + fixture-scoped reset in tests.

**[Minor] RL-11 `app/services/gateway_service.py:155,194,203,209` — `call_record: object | None` with `# type: ignore[arg-type]` at both `complete_attempt` sites.** Type it `RealProviderCall | None` (import from `models.real_provider_quota`) and drop the ignores — the ignore codes happen to be correct today (mypy silent), but the `object` boundary defeats the checker for the quota path.

**[Minor] RL-11/TY-4 `app/providers/groq.py:5,66-94` — `Any` confined to the Groq parser.** Better than the previous wrong-code ignores (mypy now passes this file), but `dict[str, Any]` still flows unchecked into `ChatMessage.content`. Acceptable as an adapter-local compromise; a `TypedDict`/Pydantic provider-response model would close it.

**[Minor] `backend/app/services/routing_service.py:43-53` — explicit-model selection bypasses policy validation,** and catalog metrics are static per-provider constants (cheapest≡fastest winner). Validate the policy before the explicit-model shortcut if unknown-policy rejection must be unconditional; document that catalog numbers are estimates, not measurements.

**[Minor] `backend/tests/test_security_and_health.py:104-129` — test overclaims scope.** Name/docstring promise "chat, stream, chaos" but the body asserts only policies + one non-streaming chat. Rename or extend (stream + chaos through default wiring are exactly the B1-R/N2-adjacent paths still unproven).

**[Minor] Ledger fidelity (carried, now the only B1/M12 remainder):** timeouts record `outcome="http_error", http_status=504` (`gateway_service.py:103-108,207-212`; adapters map timeouts to `ProviderError(504)`), and non-`ProviderError` send failures (e.g. Groq non-stream empty-choices parse paths, session commit failures in `complete_attempt` itself) leave `outcome="reserved"` forever — attempts are still consumed (safe direction), but §1.3 outcome taxonomy (`timeout`/`connection_error`) is never emitted. Wrap `_invoke_provider`/stream bodies with a generic `except Exception` that completes the ledger (`outcome="error"`) before re-raising.

No new Blockers. No RL-1…RL-12 violations in `backend/app` (grep-clean for `print(`/bare except/TODO/`os.environ`/`time.sleep`); audit.py confirms only the 4 carried minors below.

---

## 4. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status --short; git log --oneline -5; git diff --stat HEAD` | HEAD `c40e465` (unchanged); 13 tracked files modified, 361+/121−; Phase-2 files still largely **untracked** (groq/mock/quota/resilience/tests/lookup/docs) — nothing new committed since rereview |
| `python -m pytest -q` (`backend/`, system Python `C:\Python312`) | **11 passed, 6 skipped**, 13 warnings, exit 0, 1.06s. Skipped = the same 6 async tests (pytest-asyncio **not installed** in this env; `asyncio_mode` unknown-option + `PytestUnhandledCoroutineWarning`). New passing test: `test_default_wiring_mock_mode_and_routing_policies`. Collected: 17. |
| `python -m ruff check .` | **Not run — ruff not installed** (`No module named ruff`; binary also absent). requirements.txt lists `ruff>=0.7.0`; env does not have it. |
| `python -m mypy app` (mypy 1.11.0; **no `[tool.mypy]` config** in pyproject) | **FAIL — 5 errors in 3 files** (was 9): `config.py:49` ×3 call-arg (no pydantic plugin), `resilience.py:62` PEP 695 valid-type, `factory.py:27` list-item (`supported_models` invariance, Gemini unannotated). Groq's 5 previous errors fixed. |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **4 minor, 0 blocker/major** (was 1/2/4): EX005 log-and-raise ×3 (`evaluation.py:46`, `authentication.py:30`, `team_service.py:38`), FN003 `api/gateway.py:24` (6 params). ASYNC001 and both LG003 findings fixed. |
| `Get-Date` (for timestamp) | **Not run — shell permission denied** mid-session (intermittent); report timestamp is date-level `2026-12-22 (+05:30)`. |

Mock mode only throughout; `.env` never read/printed; 0 real provider calls.

---

## 5. Must-fix-before-Phase-3 vs can-defer

**Must fix (gate still FAIL — evidence/tooling items only, no code Blockers):**
1. **Run the async suite for real:** provision pytest-asyncio (requirements already lists it) in the dev/CI env, re-run `pytest -q` to 17 passed / 0 skipped, and make CI fail on skipped async tests. Until then breaker/quota/Groq-gate/auth-valid paths are unexecuted claims.
2. **M1 repository-level auth tests:** revoked key (real `TeamRepository` + `is_active=False` row), two-team cross-resolution, hash-only storage assertion (stored `key_hash` ≠ raw, prefix only).
3. **M2 migration smoke test:** alembic upgrade against a throwaway PostgreSQL (testcontainer/CI service) asserting all Phase-1/2 tables incl. lookup.
4. **Breaker + streaming-quota integration tests:** cross-request breaker open→half-open→close through HTTP (shared `app.state` instance, short recovery); real-mode streaming reserve/complete asserted with a fake session (monkeypatched settings) — or at minimum mock-mode stream through default wiring (extends the B2 test to actually cover stream+chaos as its docstring claims).
5. **mypy/ruff honesty:** add `[tool.mypy]` (+pydantic plugin), fix the 5 errors (snippet in §3), install and run `ruff check .` in CI.

**Can defer (to Phase 3 work or later, all minor):** ledger outcome fidelity (`timeout` outcome + non-`ProviderError` completion — attempts already consumed safely), `call_record`/`Any` typing polish (N-C/N-D), lifespan-init for the gateway singleton + test isolation (N-B), routing catalog measured metrics + validate-before-explicit + Team policy enum/CHECK (M7 caveats), Groq stream `tool_calls` + non-stream empty-choices guard (Small-4 remainder), chaos/policy 403→400 (Small-5), `DATABASE_URL` SecretStr + `.env.example DEBUG=false` + settings-singleton refactor (M10 remainder), lookup wire-or-drop, log-once cleanup in auth/team/eval services (EX005 ×3), masked-prefix/HMAC pepper, Float money, content-parts schema, shared httpx client, X-Request-ID sanitisation, statement timeout.

---

## 6. Appendix

**Files reviewed:** both baseline reports; `git status/log/diff` vs HEAD `c40e465`; `backend/.env.example`, `backend/pyproject.toml`; `app/main.py`, `app/api/{gateway,health,evaluation}.py` (evaluation unchanged), `app/core/config.py` (logging/security unchanged this round), `app/db/session.py` (grep-verified), `app/models/team.py`, `app/providers/{factory,gemini,groq,mistral,mock}.py`, `app/services/{gateway_service,routing_service,quota_service,resilience,authentication,team_service}.py`; `app/models/lookup.py` (grep), `app/models/__init__.py`; all four test files. Phases 3–6 code, if any exists on disk, was not audited.

Deferred (not audited): Phase 3–6 — not specified / upcoming.

**Unverifiable in this run:** async test outcomes under a provisioned env (pytest-asyncio absent here); ruff results (not installed — audit.py + mypy used as partial substitutes, and neither replaces ruff); live PostgreSQL concurrency behaviour of the quota seed/`FOR UPDATE` path and Alembic upgrades; whether `complete_attempt` on the request-scoped session succeeds *after* a streamed response body finishes (dependency-teardown timing, real-mode only — no evidence either way); actual `LLM_MODE`/key presence and spent quota in the local `.env`/DB (never read); committed state (all Phase-2 work still uncommitted/untracked).

### Addendum — 2026-12-22 (+05:30)

Third-pass summary: B1-R streaming quota **fixed in code** (reserve in pre-flight, complete on success/`ProviderError`), N2 breaker lifetime **fixed in code** (`app.state` singleton, lazy init), M7 routing catalog+validation+tests **fixed**, B2 default-wiring **proven by a passing no-override test**, all small items fixed except chaos/policy 403 semantics, M10 remainders, and lookup dead schema. Previously-fixed items (B4, B5, M4 behaviour, M5, M6, M9, M11, M13) verified non-regressed. New minors introduced: PEP 695 mypy break, lazy-singleton race/test pollution, `object`-typed `call_record`, Groq `Any`, routing explicit-bypass, overclaiming test docstring. Tooling: pytest 11 passed / 6 async **skipped** (pytest-asyncio absent here), ruff not installed, mypy 5 errors (no config), audit.py 0 blocker / 0 major / 4 minor. Gate remains ❌ FAIL on evidence/tooling must-fixes in §5 only — no code Blockers remain.

**Gate decision: ❌ FAIL — Phase 3 must not start until the five evidence/tooling must-fixes in §5 (async suite actually run, revoked/cross-team/hash-storage tests, migration smoke test, breaker+streaming-quota integration tests, mypy/ruff green) are closed and re-verified.**
