> Last updated: 2026-12-22 (+05:30) — clock time unavailable (`Get-Date` shell command permission-denied again this session; date-level timestamp only)

# Re-Review 4 — Tomato AI Platform — Up to Phase 2 (fifth pass)

**Scope:** Cumulative Phases 1–2 only, current disk state. Baselines: `...-upto-phase2.md`, `...-rereview.md`, `...-rereview2.md`, `...-rereview3.md` (latest; its §5 must-fixes are the checklist). Spec: plan Phases 1–2 + §1/§4; `clean-production-python` RL-1…RL-12. Mock mode only; **0 real provider calls**; `LLM_MODE=real` never set by this review (one test monkeypatches the setting in-process, see below); `.env` never read.

**Gate: ❌ FAIL — Phase 3 must not start yet (evidence/tooling only; no code Blockers remain).** highlight: the TOML fix landed (ruff `app tests` green, mypy silent-green), the full suite runs green in the project venv (**20 passed, 0 skipped**), and new tests prove streaming-quota reserve/complete and revoked/two-team auth behaviour at the service layer. The gate fails narrowly on three acceptance-evidence items that remain genuinely unproven: (1) the revoked/two-team test uses a fake repository that re-implements the very `is_active` filter under test — the real `TeamRepository` SQL and hash-only DB storage are still never exercised; (2) still no Alembic/Postgres migration test; (3) no CI/fail-on-skip, and `mypy` is still absent from `requirements.txt`/the venv. Breaker HTTP-level short-circuit/recovery assertions also remain white-box only.

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 | 9 | 10 | 0 | 0 | 19 | 47% |
| **Total** | **14** | **21** | **0** | **3** | **38** | **37%** |

Comparison: rereview3 13/22/0/3 → **now 14/21/0/3** (Done/Partial/Missing/Untested). `Done` = implemented + executed test evidence (venv pytest this run).

**Git state:** HEAD still `c40e465 feat(phase-1): complete foundation, auth, models, and config`; nothing committed since rereview3. 14 tracked files modified (371+/122− vs HEAD, incl. `backend/pyproject.toml`) plus the same untracked Phase-2 files (`groq.py`, `mock.py`, `quota_service.py`, `resilience.py`, lookup model/migration, `test_providers_resilience.py`, `test_security_and_health.py`, `docs/`). Disk state audited.

---

## 1. Disposition of rereview3 must-fixes and carried items

| ID | Finding | Status now | Fresh evidence (file:line / test / tool) | Remaining gap |
|---|---|---|---|---|
| MF-1 | Async suite actually runs; fail-on-skip/CI | **Fixed in project env; CI still absent** | Venv `python -m pytest -q` → **20 passed, 0 skipped**, exit 0 (all 8 async tests ran). `.pre-commit-config.yaml:28-32` runs pytest from `backend/.venv`. No `.github/` workflow exists (glob: none); `pyproject.toml:1-4` pytest options unchanged (no `addopts`/strict/fail-on-skip) — a wrong-env (system Python) run would still skip async tests silently | Add CI (or fail-on-skip addopt) pinning the venv-equivalent env. |
| MF-2 (M1) | Revoked key via **real** TeamRepository; two-team; hash-only storage | **Partially fixed** | New `test_revoked_key_and_two_team_isolation` (`test_security_and_health.py:163-186`, async, **passed in venv**): `key_a`→team-a, revoked `key_b`→`AuthenticationError`. Hashing test (`:35-41`) still passes | The fake `RepoWithActiveFilter` (`:174-179`) re-implements the `is_active` filter in Python — the real `TeamRepository.get_active_team_by_key_hash` SQL (`team_repository.py:15-24`) is never executed, so a broken predicate there would still pass this test (circular fake, N-A). Hash-only **DB storage** still unasserted (no repository/DB write exercised). |
| MF-3 (M2) | Alembic upgrade smoke test on throwaway PG | **Still open** | No migration test exists (grep `alembic`/`migration`/`testcontainer` in tests: none; 20-test inventory grep-verified). Migrations unchanged | P1-A1 still has no executable evidence. |
| MF-4a (N2) | Breaker HTTP-level short-circuit + half-open recovery | **Partially fixed** | Cross-request persistence test (`:144-159`, passed last round, unchanged) proves `state=="open"` after 3 chaos failures on the shared `app.state` instance; isolated open/half-open/close unit test passes in venv (`test_providers_resilience.py:57-85`) | Still white-box only (`_breakers` private access `:157`): no assertion that a 4th HTTP request observably short-circuits gemini, and no half-open recovery **through HTTP**. Timing-flaky real sleep remains (`:68` `asyncio.sleep(0.1)` vs 0.05 recovery). |
| MF-4b (B1-R) | Streaming-quota reserve-before-send + complete on end/error | **Fixed\* (success path proven)** | New `test_streaming_quota_reserves_and_completes` (`:190-237`, async, **passed in venv**): monkeypatches settings to real + mocks reserve/complete at the gateway boundary; asserts `prepare_stream` reserves **before** any chunk is consumed (`call_record is reserved_call`, `reserve_mock.assert_awaited_once()` `:220-227`) and stream end completes `outcome="success", http_status=200` (`:236`). Code unchanged: reserve `gateway_service.py:173-185`, complete `:202-212` | \*Mocks persistence (no PG), success path only — error-path completion (`http_error`) and exhausted-quota streaming untested at gateway level; token-level ordering vs first chunk is proven by the pre-consumption assert. Ledger fidelity minors remain (below). |
| MF-5a (B008 TOML) | `ignore=["B008"]` swallowed by `[tool.mypy]` | **Fixed** | `pyproject.toml:10-16` now: `[tool.ruff.lint]` with `ignore=["B008"]` (`:12`) **above** intact `[tool.mypy]` (`:14-16`); system mypy runs warning-free (previous `Unrecognized option: ignore` gone); venv `ruff check app tests` → **All checks passed!** | `ruff check .` still red on 18 autogenerated-alembic errors (below). |
| MF-5b (env manifest) | mypy in requirements; one env for all tools | **Still open** | `requirements.txt:1-15` unchanged — **no `mypy`** (pytest-asyncio `:11`, ruff `:12` present). Venv: `python -m mypy` → `No module named mypy`. System mypy: **Success, 32 files** | Add `mypy` to the manifest and install it in the venv (and a mypy pre-commit hook — none exists, `.pre-commit-config.yaml:1-32`). |
| MF-5c (ruff scope) | `ruff check .` vs pre-commit scope | **Partially fixed** | `ruff check app tests` green (above). `ruff check .` → **18 errors, all in `alembic/versions/*.py`** (UP035/I001/UP007/E501 on autogenerated files, pre-existing; pylint already ignores alembic, ruff config has no exclusion) | Add ruff `extend-exclude = ["alembic"]` (or accept/document the scoped command as the gate). |
| B1-R/M12 ledger fidelity | Timeout outcome; non-`ProviderError` completion | **Still open (minor)** | Grep `gateway_service.py`: only `outcome="success"` (`:99,204`) and `outcome="http_error"` (`:107,211`); excepts catch only `ProviderError` (`:101,205`) — timeouts still record `http_error`+504, other exceptions leave `reserved` (attempts still consumed — safe direction) | Emit `timeout` outcome; generic-except completion before re-raise. |
| N-C `call_record` typing | Still open | `gateway_service.py:195` `object \| None`, `# type: ignore[arg-type]` `:204,210` (mypy-clean only because ignores are correct) | Type `RealProviderCall \| None`, drop ignores. |
| N-D Groq `Any` | Still open (accepted-local) | `groq.py:5,66-94` `dict[str, Any]` parser, mypy-clean | TypedDict/Pydantic response model. |
| N-B lazy singleton | Still open | Only `app.state.gateway_service` assignment is the lazy one (`api/gateway.py:19`); no `lifespan` anywhere in `app/` (grep); tests reset `app.state.gateway_service = None` (`test_security_and_health.py:116,146`) | Lifespan-init + fixture isolation; lazy-create race on concurrent first requests. |
| M7 caveats | Still open (minors) | Explicit-model bypass intact (`routing_service.py:43-50` before validation `:52-53`); static per-provider catalog (`:17-21`, cheapest≡fastest winner); `Team.routing_policy` still `String(32)` (`team.py:25`) | Validate-first; measured metrics; enum/CHECK. |
| Groq stream tool_calls / non-stream empty | Still open | Stream delta content-only (`groq.py:148-170`); non-stream returns `_parse_response` unguarded (`:136`; guard only in stream `:145-146`) | Emit tool-call chunks; `ProviderError(502)` on empty choices non-stream. |
| Chaos/policy 403→400 | Still open | `gateway_service.py:52`, `routing_service.py:53` still `PolicyViolationError` | 400-class error. |
| M10 remainder | Still open | `config.py:16` `DATABASE_URL: str`; `:52` import-time singleton; `.env.example:3` `DEBUG=true` | All unchanged. |
| Lookup wire-or-drop | Still open | Grep `lookup` in `app/services`: none; dead model+migration only | Wire or drop. |
| EX005 ×3 / FN003 | Still open | audit.py identical 4 minors (`evaluation.py:46`, `authentication.py:30`, `team_service.py:38`, `api/gateway.py:24`) | Log-once cleanup; keyword-only endpoint params. |
| Carried minors (prefix/HMAC, Float, content-parts, shared httpx, X-Request-ID, statement timeout, generic-500 test) | Still open (unchanged) | Grep-verified unchanged: `security.py:7,14`; `team.py:23`; `schemas/chat.py`; per-request `AsyncClient` ×3 (`gemini.py:126`, `groq.py:119`, `mistral.py:89`); `main.py:33` raw header; `session.py:17` pool-timeout only | None regressed; all deferrable. |

### Regression pass — previously Fixed items

| ID | Item | Now | Evidence |
|---|---|---|---|
| B1/B1-R quota core (stream+non-stream) | Reserve-before-send, complete, clamp, seed-race | ✅ No regression | `gateway_service.py:76-109,148-213`, `quota_service.py:25-76` unchanged; streaming-quota + exhausted-quota tests **passed in venv** |
| B2 default wiring | Factory mocks, stream+chaos default test | ✅ No regression | `factory.py:14-27`; default-wiring test (chat+chaos-stream) passed |
| B3 Groq adapter | Real HTTP, gated, empty-stream guard | ✅ No regression | `groq.py:42-170`; mock-gate test passed in venv |
| B4 | No real fallback; retries=0 real | ✅ No regression | `gateway_service.py:94,141-142,165-169`; `resilience.py:72`; `config.py:22` |
| B5/M11 | Header keys, SecretStr, bounds, Gemini alias/guard | ✅ No regression | `gemini.py:32-133`, `config.py:16-27` current (DATABASE_URL str is the carried M10 minor, not a regression) |
| M4/M5/M6/M9/M13/M7-core | Retry, error handlers, streaming preflight, DB timeouts, chaos, catalog routing | ✅ No regression | Code unchanged in substance; all related tests passed in venv (18→20 suite) |
| RL scan | `print`/bare except/TODO/`os.environ`/`time.sleep` in `app/` | ✅ Clean | Grep: no matches in `backend/app`; audit.py 0 blocker/major |

---

## 2. Updated counts — rows that changed this pass

**Phase 1: unchanged** (Done 5 / Partial 11 / Missing 0 / Untested 3) — the new revoked/two-team test is fake-repository-based, so A3/A6/T7 stay Partial; T13 stays Partial (migration test still absent).

**Phase 2** (was Done 8 / Partial 11): A7 quota acceptance ⚠️→✅ (streaming reserve-before-send + complete proven at gateway level; exhausted-cap test executed in venv). All else unchanged. **Done 9 / Partial 10.**

**Total: Done 14 / Partial 21 / Missing 0 / Untested 3 of 38 (37% Done)**, vs rereview3 Done 13 / Partial 22 / Missing 0 / Untested 3.

---

## 3. New findings in changed code

**[Minor] RL-12 (testing.md TS-10/TS-14) `backend/tests/test_security_and_health.py:163-186` — revoked/two-team test is circular.** `RepoWithActiveFilter` re-implements the `is_active` predicate in the fake, so the test passes even if the real `TeamRepository` query (`team_repository.py:20`) regressed (e.g. predicate dropped). It proves `authenticate_api_key`'s hash→401 translation, not repository behaviour. Fix: exercise the real repository against a test session (SQLite/Postgres test DB or a session fake that honours the `where` clause semantics), including a persisted `is_active=False` row and a stored-hash assertion (`key_hash != raw`, prefix-only exposure).

**[Minor] Tooling — `backend/pyproject.toml` pytest config has no fail-on-skip and no CI exists.** With the venv the suite is green (20/0 skipped), but nothing prevents a wrong-env run from exiting 0 with async tests skipped (system Python does exactly that — 8 async tests now). Add `addopts = "--strict-config"` plus a CI workflow on the provisioned env; consider `asyncio_default_fixture_loop_scope` to silence the pytest-asyncio deprecation warning seen in venv runs.

**[Minor] Tooling — `ruff check .` is red while the scoped gate is green.** 18 errors, all in autogenerated `alembic/versions/*.py` (UP035/I001/UP007/E501). Either add `extend-exclude = ["alembic"]` to `[tool.ruff]` (mirroring pylint's existing `ignore-paths`, `pyproject.toml:23`) or document `ruff check app tests` as the canonical gate — currently two reasonable commands disagree.

**[Minor] `backend/tests/test_security_and_health.py:190-237` — streaming-quota test monkeypatches the shared `settings` singleton's `LLM_MODE`.** `monkeypatch.setattr(gs_mod.settings, "LLM_MODE", "real")` is correctly reverted by pytest, but it mutates the process-wide settings object other tests share — the same isolation smell as the `app.state.gateway_service = None` resets (`:116,146`). Acceptable today; a settings-fixture override would be cleaner.

No new Blockers or Majors in application code; no new RL-1…RL-12 violations in `backend/app` (audit.py + grep clean apart from carried minors).

---

## 4. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status --short; git log --oneline -3; git diff --stat HEAD` | HEAD `c40e465` (unchanged, nothing committed since rereview3); 14 tracked files modified 371+/122−; Phase-2 files still untracked |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **20 passed, 0 skipped**, 1 warning (pytest-asyncio fixture-loop-scope deprecation + Starlette/httpx), exit 0, 1.46s — authoritative project env |
| `python -m pytest -q` (system Python) | Not re-run this pass (last pass: 11 passed / 6 skipped; system env still lacks pytest-asyncio, now 8 async tests would skip there) |
| `.venv\Scripts\ruff.exe check app tests` | **All checks passed!** exit 0 |
| `.venv\Scripts\ruff.exe check .` | **FAIL — 18 errors**, all in `alembic/versions/*.py` autogenerated files (UP035/I001/UP007/E501); zero in `app/`/`tests/` |
| `python -m mypy app` (system, mypy 1.11.0, `[tool.mypy]`+pydantic plugin) | **Success: no issues found in 32 source files** — and the previous `Unrecognized option: ignore` warning is **gone** (TOML fix verified from both sides) |
| `.venv\Scripts\python.exe -m mypy app` | Not run — `No module named mypy` in venv (absent from `requirements.txt:1-15`) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` (repo root, system python) | **4 minor, 0 blocker/major** (unchanged): EX005 ×3 (`evaluation.py:46`, `authentication.py:30`, `team_service.py:38`), FN003 (`api/gateway.py:24`) |
| `Get-Date` | **Not run — shell permission denied** for this command (repeated attempts); date-level timestamp used |

Mock mode only; `.env` never read/printed (the streaming-quota test's in-process `LLM_MODE="real"` monkeypatch with mocked reserve/complete made no provider call); 0 real provider calls by this review. Black/pylint pre-commit hooks not invoked this pass.

---

## 5. Remaining must-fix-before-Phase-3 vs can-defer

**Must fix (gate still FAIL — test/config-only, smallest first):**
1. **M1 done properly:** replace/augment the fake-repo revoked test with real-`TeamRepository` coverage (revoked row, two-team resolution, stored hash-only + masked prefix) against a test DB session.
2. **M2 migration smoke test:** Alembic upgrade on throwaway PostgreSQL asserting Phase 1–2 tables.
3. **One-env tooling:** add `mypy` to `requirements.txt` (and install in venv), add a mypy pre-commit hook, add CI with fail-on-skip (or `--strict-config` addopt) so wrong-env runs cannot go green; add ruff alembic exclusion so `ruff check .` and the scoped gate agree.
4. **Breaker behavioural assertions:** 4th-request short-circuit + half-open recovery through HTTP (complete MF-4a); streaming-quota error-path completion assertion (complete MF-4b). (Small; can ride along with #1's test work.)

**Can defer (all carried minors, non-blocking for Phase 3):** ledger outcome fidelity (`timeout` outcome + non-`ProviderError` completion), `call_record` typing (N-C), Groq `Any`/TypedDict (N-D), lifespan-init singleton + test isolation (N-B), routing validate-first/catalog-measurement/Team enum (M7 caveats), Groq stream `tool_calls` + non-stream empty-choices guard, chaos/policy 403→400, `DATABASE_URL` SecretStr + `.env.example DEBUG=false` + settings-singleton refactor (M10 remainder), lookup wire-or-drop, EX005 log-once ×3 + FN003, masked-prefix/HMAC pepper, Float money, content-parts schema, shared httpx client, X-Request-ID sanitisation, statement timeout, fake-clock breaker test, generic-500-handler test, test-settings mutation isolation (§3).

---

## 6. Appendix

**Files reviewed:** all four baseline reports; git status/log/diff vs `c40e465` (incl. `pyproject.toml`); `backend/pyproject.toml`, `requirements.txt`, `.env.example` (grep), `.pre-commit-config.yaml`; `app/main.py` (grep), `app/api/gateway.py` (app.state, grep), `app/core/config.py`, `app/db/session.py` (grep), `app/models/team.py`, `app/providers/{factory,gemini,groq}.py`, `app/services/{gateway_service,routing_service,quota_service,resilience,authentication,team_service}.py`; lookup/settings usage (grep); full 20-test inventory + the two new tests in full; RL grep scan of `backend/app`. Venv interpreter used for authoritative pytest/ruff runs, system Python for mypy/audit.py.

Deferred (not audited): Phase 3–6 — not specified / upcoming.

**Unverifiable in this run:** real-PostgreSQL behaviour of quota seeding/`FOR UPDATE` under concurrency and Alembic upgrades (no PG test exists; `.env`/DB never read or contacted); black/pylint hook results (not invoked); whether `complete_attempt` on the request session succeeds after a streamed body finishes in real mode against a real DB (only mocked-session evidence exists); exact clock time (Get-Date denied); committed state (all Phase-2 work still uncommitted/untracked).

### Addendum — 2026-12-22 (+05:30, time unavailable)

Fifth-pass summary: rereview3's five must-fixes are now four-fifths closed — TOML/B008 fixed (ruff `app tests` green, mypy warning gone), async suite runs green in the venv (20/0 skipped), streaming-quota reserve/complete proven at gateway level, default-wiring stream+chaos proven, breaker cross-request persistence proven. Remaining gate items: revoked/two-team test is fake-repository-circular (real repo + hash-storage unproven), no migration smoke test, no CI/fail-on-skip and `mypy` still missing from requirements/venv, breaker recovery/short-circuit still white-box, streaming-quota error path untested. No regressions in any previously-fixed item (full pass in §1); new findings are all Minor (circular fake, no-CI, ruff-scope disagreement, settings-mutation in the new test). Counts: Done 14 / Partial 21 / Missing 0 / Untested 3 (was 13/22/0/3).

**Gate decision: ❌ FAIL — Phase 3 must not start until the four test/config must-fixes in §5 are closed and re-verified (no code Blockers remain; this is now purely an evidence gate, and it is close).**
