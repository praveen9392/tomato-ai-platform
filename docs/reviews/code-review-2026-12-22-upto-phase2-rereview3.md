> Last updated: 2026-12-22 (+05:30) — clock time unavailable (`Get-Date` shell command permission-denied in this session; date-level timestamp only)

# Re-Review 3 — Tomato AI Platform — Up to Phase 2 (fourth pass)

**Scope:** Cumulative Phases 1–2 only, current disk state. Baselines: `...-upto-phase2.md`, `...-rereview.md`, `...-rereview2.md` (latest; §5 must-fixes + disposition table are the checklist). Spec: plan Phases 1–2 + §1/§4; `clean-production-python` RL-1…RL-12. Mock mode only; **0 real provider calls**; `LLM_MODE=real` never set; `.env` never read.

**Gate: ❌ FAIL — Phase 3 must not start yet (evidence/tooling only; no code Blockers remain).** highlight: with the project's own venv the full suite now executes — **18 passed, 0 skipped** — mypy passes, audit.py is down to 4 minors, and the breaker-persistence + default stream/chaos tests pass. The gate fails narrowly on: (a) no repository-level revoked/cross-team/hash-storage auth tests, (b) no Alembic/Postgres migration test, (c) no streaming-quota integration test, (d) ruff is red from a one-line TOML bug introduced with the mypy config (§3, N-A). All remaining must-fixes are test/config-only and small.

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 | 8 | 11 | 0 | 0 | 19 | 42% |
| **Total** | **13** | **22** | **0** | **3** | **38** | **34%** |

Comparison: first review 1/23/9/5 → rereview 5/30/0/3 → rereview2 10/25/0/3 → **now 13/22/0/3** (Done/Partial/Missing/Untested). `Done` = implemented + executed test evidence (venv pytest this run); items whose only evidence was async tests are now credited because those tests **ran and passed in the venv** (see Tooling for the dual-env caveat).

**Git state:** HEAD still `c40e465 feat(phase-1): complete foundation, auth, models, and config`. Nothing new committed; 14 tracked files modified (371+/122−, now incl. `backend/pyproject.toml`) plus the same untracked Phase-2 files (`groq.py`, `mock.py`, `quota_service.py`, `resilience.py`, lookup model/migration, tests, `docs/`). Disk state audited.

---

## 1. Disposition of rereview2 must-fixes and remaining items

| ID | Finding | Status now | Fresh evidence (file:line / test / tool) | Remaining gap |
|---|---|---|---|---|
| MF-1 (Tooling-1) | Async suite silently skipped | **Fixed in project env** | `backend/.venv/Scripts/python.exe -m pytest -q` → **18 passed, 0 skipped** (1 warning), exit 0 — all 6 previously-skipped async tests executed and passed. System Python (`C:\Python312`, no pytest-asyncio) still shows 11 passed / 6 skipped — env-dependent, not code-dependent. `.pre-commit-config.yaml:28-32` runs pytest from `backend/.venv` | No CI (`.github/` absent) and no fail-on-skip config in `pyproject.toml` (`asyncio_mode` only, `:1-4`) — a wrong-env run still goes green-with-skips. Add CI or `addopts` guard. |
| MF-2 (M1) | Revoked-key + cross-team repo tests; hash-only storage | **Still open** | Auth tests unchanged: `test_authenticate_api_key_valid_and_invalid` (`test_security_and_health.py:44-58`, now **passed** in venv) covers valid + unknown only, via `FakeRepo` bypassing `TeamRepository.is_active` filter; hashing test (`:35-41`) asserts hash≠raw in memory | Revoked (`is_active=False` at repository level), two-team cross-resolution, and DB hash-only storage assertions still **absent** (18-test inventory grepped; no new auth test). |
| MF-3 (M2) | Alembic/Postgres migration smoke test | **Still open** | No migration test exists (grep `alembic`/`upgrade` in tests: none); migrations themselves unchanged and model-synced by inspection (prior passes) | P1-A1 ("app starts and connects to PostgreSQL") still has no executable evidence. |
| MF-4a (N2) | Cross-request breaker test | **Fixed\*** | New `test_cross_request_circuit_breaker_persists_in_app_state` (`test_security_and_health.py:144-159`) **passed**: 3 chaos-failed HTTP requests → `breaker.state == "open"` on the shared `app.state` instance; isolated open/half-open/close unit test also passed in venv (`test_providers_resilience.py:57-85`) | \*White-box (reads private `_breakers`, `:157`); does not assert HTTP-level short-circuit on the 4th request or half-open recovery through HTTP (recovery proven only at unit level). Timing-flaky sleep remains (`asyncio.sleep(0.1)` vs 0.05 recovery, `:68`). |
| MF-4b (B1-R test) | Streaming-quota reserve/complete test | **Still open (test); code Fixed** | Code verified last round and unchanged: reserve in `prepare_stream` (`gateway_service.py:173-185`), complete on stream end/error (`:202-212`). Default-wiring **mock stream** now tested: chaos-stream through real factory asserts 200 + `[DONE]` (`test_security_and_health.py:130-141`, passed) — but in mock mode no quota code executes | No real-mode (fake-session/settings) streaming reserve/complete test. Ledger-fidelity minors also still open: timeout→`http_error` (no `timeout` outcome), non-`ProviderError` failures never complete (`gateway_service.py:101,205` catch only `ProviderError`). |
| MF-4c (B2) | Default-wiring stream+chaos coverage/docstring | **Fixed** | Same test now covers non-stream chat + chaos-stream via real factory (`:121-141`, passed); docstring (`:105`) is now accurate | Non-stream chaos and explicit-model default paths still untested (minor). |
| MF-5a (Tooling-2) | mypy config + errors | **Fixed\*** | `[tool.mypy]` added (`pyproject.toml:13-15`, pydantic plugin); system `python -m mypy app` → **Success: no issues found in 32 files** (was 5 errors; Groq/PEP 695/factory all clean). Venv has **no mypy installed** (`No module named mypy`) — `mypy` is absent from `requirements.txt:1-15` | \*New TOML bug (N-A below): the `[tool.mypy]` insertion swallowed ruff's `ignore=["B008"]`, so mypy warns `Unrecognized option: ignore` and ruff now fails B008. Add `mypy` to requirements/dev env. |
| MF-5b (Tooling-2) | ruff installed + green | **Still open — regressed by MF-5a fix** | Venv `ruff check .` → **25 errors** (18 in autogenerated `alembic/versions/*` UP/I/E501 + 7× B008 in `app/`); `ruff check app tests` → **7 B008 errors** (`evaluation.py:27,35`, `gateway.py:27-29`, `health.py:24`, `authentication.py:37`), all `Depends(...)` defaults. System Python still has no ruff | Root cause is the TOML placement (N-A) — one-line move restores the B008 ignore; alembic errors are pre-existing autogenerated style (pre-commit scope is `app`+`tests` only, `.pre-commit-config.yaml:12`). |
| Small: N-C `call_record: object` typing | Still open | `gateway_service.py:195` `object \| None`, `# type: ignore[arg-type]` at `:204,210` (mypy now silent because ignores are correct — but the boundary is still untyped) | Type as `RealProviderCall \| None`, drop ignores. |
| Small: N-D Groq `Any` | Still open (accepted-local) | `groq.py:5,66-94` `dict[str, Any]` parser; mypy-clean | TypedDict/Pydantic response model would close it; minor. |
| Small: N-B lazy singleton race/pollution | Still open | `api/gateway.py:14-20` unchanged lazy `app.state` creation (no lock/lifespan); both new tests reset `app.state.gateway_service = None` (`test_security_and_health.py:116,146`), leaving shared breaker state across tests | Lifespan-init + fixture reset. |
| Small: M7 caveats | Still open (minors) | `routing_service.py:43-50` explicit-model return precedes policy validation `:52-53`; catalog static per-provider (`:17-21`, cheapest≡fastest winner groq); `Team.routing_policy` still `String(32)` (`models/team.py:25`) | Validate policy first; measured/per-model metrics; enum/CHECK on the column. |
| Small: Groq stream tool_calls / non-stream empty choices | Still open | Stream delta content-only (`groq.py:156,167`); `chat_completion` has no empty-choices guard (`:136` returns `_parse_response` directly; guard exists only in stream `:145-146`) | Emit `tool_calls` chunks; guard non-stream empty choices with `ProviderError(502)`. |
| Small: chaos/policy 403→400 | Still open | `gateway_service.py:52`, `routing_service.py:53` still `PolicyViolationError` (403) | 400-class validation error. |
| Small: M10 remainder | Still open | `config.py:16` `DATABASE_URL: str`; `:52` import-time singleton; `.env.example:3` still `DEBUG=true` | All three unchanged. |
| Small: lookup wire-or-drop | Still open | Grep `lookup` in `app/services`: none; model/migration still dead schema | Wire or drop. |
| Small: EX005 log-and-raise ×3 | Still open | audit.py: `evaluation.py:46`, `authentication.py:30`, `team_service.py:38` (unchanged files) | Log once at boundary (M8 remainder). |
| Small: masked prefix/HMAC; Float money; content-parts; shared httpx; X-Request-ID sanitisation; statement timeout | Still open (unchanged) | `security.py:7,14` plain SHA-256/first-16 prefix; `team.py:23`/`usage_record.py:39` Float; `schemas/chat.py` unchanged; per-request `AsyncClient` ×3 (`gemini.py:126`, `groq.py:119`, `mistral.py:89`); `main.py:33` raw header; `session.py:17` pool_timeout only, no statement timeout | All carried minors, none regressed. |
| Small: timing-flaky breaker test | Still open (minor) | `test_providers_resilience.py:68` `await asyncio.sleep(0.1)` vs `recovery_seconds=0.05` (`:60`) — passed in venv this run | Inject fake clock. |

### Regression pass — previously Fixed items

| ID | Item | Now | Evidence |
|---|---|---|---|
| B1 non-stream quota | Reserve→complete, clamp, seed-race | ✅ No regression | `gateway_service.py:76-109`, `quota_service.py:25-76` unchanged; exhausted-quota async test **passed in venv** |
| B1-R stream quota (code) | Reserve in pre-flight, complete on end/error | ✅ No regression | `gateway_service.py:148-213`, `api/gateway.py:34-51` |
| B2/M7 core | Mock factory (explicit models), catalog routing | ✅ No regression | `factory.py:14-27`, `routing_service.py:17-66`; default-wiring + policy tests passed |
| B3/B5/M11 | Groq/Gemini adapters, gates, header keys, SecretStr, alias+guarded decode | ✅ No regression | `groq.py:42-170`, `gemini.py:32-133` current; Groq mock-gate + Mock tests passed in venv |
| B4 | No real fallback / retries=0 real | ✅ No regression | `gateway_service.py:94,141-142,165-169`; `resilience.py:72`; `config.py:21-22` |
| M4 | retry narrow/jitter/real-0 | ✅ Behaviour intact | `resilience.py:62-82` (PEP 695 now mypy-clean via `python_version="3.12"` — the earlier mypy error is gone, see MF-5a) |
| M5 | Error handlers (validation no-echo, generic 500, one shape) | ✅ No regression | `main.py` handlers intact; validation test passed; generic-500 still untested (carried minor) |
| M6 | Streaming pre-flight, no mid-stream switch | ✅ No regression | `prepare_stream` + single-provider stream; chaos-stream default test passed |
| M9 | DB timeouts | ✅ No regression | `session.py:17-18` (pool + connect), ready `wait_for` (`health.py:27`) |
| M13 | Chaos forces failure | ✅ No regression | Both paths record+raise/skip; chaos tests (fake + default stream) passed |
| RL scan | `print`/bare except/TODO/`os.environ` in app | ✅ Clean | Grep-clean (carried); audit.py 0 blocker/major |

---

## 2. Updated counts — rows that changed this pass

**Phase 1: unchanged** — Done 5 / Partial 11 / Missing 0 / Untested 3 (T2/T4/A1 still 🧪; A3/A6 still Partial — revoked/cross-team tests absent).

**Phase 2** (was Done 5 / Partial 14): T8 retry+breaker ⚠️→✅ (wired + cross-request persistence test passed + isolated unit passed in venv), A3 breaker acceptance ⚠️→✅ (open proven cross-request, recovery proven unit-level), A5 streaming/tool tests ⚠️→✅ (all sync+async mock tests now executed green in venv, incl. default-wiring stream). T9/A4/T5/T6/A1 remain ✅. **Done 8 / Partial 11.**

**Total: Done 13 / Partial 22 / Missing 0 / Untested 3 of 38 (34% Done)**, vs rereview2 Done 10 / Partial 25 / Missing 0 / Untested 3.

---

## 3. New findings in changed code

**[Major] Tooling — `backend/pyproject.toml:13-16`: `[tool.mypy]` insertion swallowed ruff's `ignore = ["B008"]`.** The ignore now lives under `[tool.mypy]` (mypy: `Unrecognized option: ignore = ['B008']`), so `[tool.ruff.lint]` has no ignore and venv ruff fails with 7× B008 on legitimate FastAPI `Depends(...)` defaults (`app/api/evaluation.py:27,35`, `app/api/gateway.py:27-29`, `app/api/health.py:24`, `app/services/authentication.py:37`). Fix — move the ignore back above the mypy section:
```toml
[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM"]
ignore = ["B008"]

[tool.mypy]
python_version = "3.12"
plugins = ["pydantic.mypy"]
```

**[Minor] `backend/requirements.txt:1-15` — environment is not reproducible from one manifest.** The venv (per `.pre-commit-config.yaml`) has pytest-asyncio + ruff but **no mypy**; system Python has mypy but no pytest-asyncio/ruff. `mypy` is simply absent from requirements. Add it (dev requirements) so `pytest`/`ruff`/`mypy`/`audit.py` all run from the same env; until then, "green" depends on which interpreter you pick.

**[Minor] `backend/tests/test_security_and_health.py:157` — breaker test is white-box and incomplete.** It asserts private `_breakers["gemini"].state == "open"` after 3 chaos failures but never asserts the observable behaviour (4th request short-circuits gemini to fallback/503) nor half-open recovery through HTTP. Prefer a behavioural assertion (response provider/model on request 4, then recovery after `recovery_seconds`) alongside the state check.

**[Minor] `backend/pyproject.toml` / repo root — no CI, no fail-on-skip.** There is no `.github/` workflow; the only gate is local pre-commit (`.pre-commit-config.yaml`). A run in the wrong env (system Python) still exits 0 with 6 skipped async tests. Add CI running the venv-equivalent env with `--strict-config`/fail-on-skip, or an `addopts` guard.

No new Blockers; no new RL-1…RL-12 violations in `backend/app` code (grep + audit.py clean apart from carried minors).

---

## 4. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status --short; git log --oneline -3` | HEAD `c40e465` (unchanged); 14 tracked files modified incl. `backend/pyproject.toml`; Phase-2 files still untracked (groq/mock/quota/resilience/lookup/tests/docs) |
| `git diff --stat HEAD` + `git diff HEAD -- backend/pyproject.toml` | 371+/122−; pyproject diff is the 4-line `[tool.mypy]` insertion with the B008-ignore misplacement (§3) |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **18 passed, 0 skipped**, 1 warning (Starlette/httpx deprecation), exit 0, 1.79s — **authoritative project env** (pre-commit points here) |
| `python -m pytest -q` (system `C:\Python312`) | 11 passed, **6 skipped** (pytest-asyncio absent), exit 0 — reported for honesty; do not quote this env's result as the suite result |
| `.venv\Scripts\ruff.exe check .` | **FAIL — 25 errors**: 7× B008 in `app/` (TOML bug, §3) + 18 in autogenerated `alembic/versions/*` (UP035/I001/UP007/E501, pre-existing; pre-commit scope excludes alembic) |
| `.venv\Scripts\ruff.exe check app tests` | **FAIL — 7 errors**, all B008 listed in §3 |
| `python -m ruff check .` (system) | Not run — ruff not installed in system Python |
| `python -m mypy app` (system, mypy 1.11.0, new `[tool.mypy]` config) | **Success: no issues found in 32 source files** (plus warning: `pyproject.toml: [mypy]: Unrecognized option: ignore = ['B008']`) |
| `.venv\Scripts\python.exe -m mypy app` | Not run — mypy not installed in venv (absent from requirements.txt) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **4 minor, 0 blocker/major** (unchanged): EX005 ×3 (`evaluation.py:46`, `authentication.py:30`, `team_service.py:38`), FN003 (`api/gateway.py:24`) |
| `Get-Date` | **Not run — shell permission denied** for this command in this session; timestamp is date-level (see header) |

Mock mode only; `.env` never read/printed; 0 real provider calls. No `.github/` CI exists; `.pre-commit-config.yaml` local hooks (black/ruff/pylint/audit.py/pytest via `backend/.venv`) are the only automated gate, and ruff/black/pylint hooks were not run this pass beyond the direct ruff invocations above.

---

## 5. Remaining must-fix-before-Phase-3 vs can-defer

**Must fix (gate still FAIL — all test/config-only, ordered smallest first):**
1. **Fix `pyproject.toml` TOML placement** (move `ignore=["B008"]` back under `[tool.ruff.lint]`, §3 snippet) → venv `ruff check app tests` green; add `mypy` to requirements so one env runs everything.
2. **M1 repository-level auth tests:** revoked key via real `TeamRepository` (`is_active=False`), two-team cross-resolution, hash-only storage assertion.
3. **M2 migration smoke test:** Alembic upgrade on throwaway PostgreSQL asserting Phase 1–2 tables.
4. **Streaming-quota test:** real-mode reserve/complete with fake session+settings (and breaker HTTP-level short-circuit/recovery assertions to complete MF-4a).
5. **CI/fail-on-skip:** a workflow (or equivalent) running the provisioned env so skipped async tests can never again masquerade as green.

**Can defer (minors, non-blocking for Phase 3):** ledger outcome fidelity (`timeout` outcome, non-`ProviderError` completion — attempts already consumed safely), `call_record` typing + Groq `Any` (N-C/N-D), lifespan-init gateway singleton + test isolation (N-B), routing explicit-bypass/catalog-measurement/Team enum caveats (M7), Groq stream `tool_calls` + non-stream empty-choices guard, chaos/policy 403→400, `DATABASE_URL` SecretStr + `.env.example DEBUG=false` + settings-singleton refactor (M10 remainder), lookup wire-or-drop, EX005 log-once ×3, FN003 endpoint params, masked-prefix/HMAC pepper, Float money, content-parts schema, shared httpx client, X-Request-ID sanitisation, statement timeout, timing-flaky breaker sleep (fake clock), alembic ruff exclusions, generic-500-handler test.

---

## 6. Appendix

**Files reviewed:** all three baseline reports; git status/log/diff vs `c40e465`; `backend/pyproject.toml`, `backend/requirements.txt`, `backend/.env.example`, `.pre-commit-config.yaml`; `app/main.py`, `app/api/{gateway,health,evaluation}.py`, `app/core/config.py`, `app/db/session.py` (grep), `app/models/team.py`, `app/providers/{factory,gemini,groq,mistral,mock}.py`, `app/services/{gateway_service,routing_service,quota_service,resilience,authentication,team_service}.py`; lookup usage (grep); all four test files (full inventory by grep). Absolute `.venv` interpreter used for authoritative pytest/ruff runs.

Deferred (not audited): Phase 3–6 — not specified / upcoming.

**Unverifiable in this run:** ruff-clean state after the TOML fix (fix not applied — read-only review); black/pylint pre-commit hooks (not invoked); live PostgreSQL quota concurrency, Alembic upgrades, and any already-spent real-call count (`.env`/DB never read or contacted; `LLM_MODE` in local `.env` unknown — mock behaviour in tests indicates mock mode effective); whether `complete_attempt` on the request session succeeds after a streamed body finishes in real mode (dependency-teardown timing); committed state (all Phase-2 work still uncommitted/untracked); exact clock time (Get-Date denied).

### Addendum — 2026-12-22 (+05:30, time unavailable)

Fourth-pass summary: the rereview2 §5 must-fixes are now mostly closed — async suite **actually runs green in the project venv (18 passed / 0 skipped)**, mypy config present and **green**, default-wiring stream+chaos test added and passing, cross-request breaker persistence test added and passing, audit.py at 0 blocker/major. Remaining gate items are narrow: ruff red from the new TOML B008 misplacement (one-line fix), no mypy in requirements/venv, no CI/fail-on-skip, no revoked/cross-team/hash-storage repository tests, no migration smoke test, no streaming-quota integration test. No regressions in previously-fixed code (B1/B1-R/B2/B3/B4/B5/M4/M5/M6/M9/M11/M13/M7-core verified intact); new findings are the TOML bug (Major, tooling), env-manifest split, white-box breaker test, and absent CI (Minors). Counts: Done 13 / Partial 22 / Missing 0 / Untested 3 (was 10/25/0/3).

**Gate decision: ❌ FAIL — Phase 3 must not start until the five test/config must-fixes in §5 are closed and re-verified (no code Blockers remain; this is now purely an evidence/tooling gate).**
