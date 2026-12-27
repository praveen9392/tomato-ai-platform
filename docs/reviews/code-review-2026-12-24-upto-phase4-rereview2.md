> Last updated: 2026-12-27 (+05:30) — clock time unavailable (`Get-Date` shell permission-denied; date-level timestamp only)

# Re-Review 2 — Tomato AI Platform — Up to Phase 4 (eleventh pass)

**Scope:** Cumulative Phases 1–4; Phase 4 fix verification + Phase 3 restoration check; Phases 5–6 deferred. Baseline: `docs/reviews/code-review-2026-12-24-upto-phase4-rereview.md` (§4 must-fixes). Git: HEAD `a1c3d40` (Phase 3 committed); Phase 4 merge content resolved and **staged** (`M ` on `api/gateway.py`, `core/exceptions.py`, `main.py`, `models/__init__.py`) but **no merge commit yet** and Phase 4 files still untracked; plus new uncommitted user-auth work (`api/auth.py`, `models/user.py`, migration `a5ced…users`, `core/security.py` JWT/PBKDF2). `git branch`/`git stash list` shell commands were permission-denied (branch/stash unverifiable beyond log/status). Mock mode intended; **0 real provider calls by this review** — however, see Tooling: the venv pytest run itself attempted a real Gemini call because the local environment loaded `LLM_MODE=real` (evidence below; suite not re-run after that discovery).

**Gate: ❌ FAIL — Phase 5 must not start.** REG-1 and B-C1 remain closed (Phase 3 restored and wired; worker lifespan-wired). The gate fails on: (1) the venv suite is now **red (15 failed / 32 passed)** through environment sensitivity — the local env loads real mode at import, tests that assume mock fail and the suite attempted a real Gemini HTTP call (quota ledger incremented in the dev DB during the run); (2) B-MIG migration *content* is now correct but still **never executed** (fixtures still `create_all`/`drop_all` the dev DB); (3) C3 success-path trace metadata is still fabricated defaults. M-typing (mypy) is the one clean win: green on re-run.

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 (carry-forward) | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 (carry-forward) | 9 | 10 | 0 | 0 | 19 | 47% |
| Phase 3 (restored) | 18 | 3 | 0 | 0 | 21 | 86% |
| Phase 4 (rereview → now) | 15 | 15 | 0 | 0 | 30 | 50% |
| **Total** | **47** | **39** | **0** | **3** | **89** | **53%** |

---

## 1. Disposition table

| ID | Finding | Status now | Fresh evidence (file:line / test / tool) | Remaining gap |
|---|---|---|---|---|
| REG-1 | Phase 3 missing from disk | **Fixed** (carried from rereview2, re-verified) | Committed `a1c3d40`, present in tree: governance commit (`governance_service.py:124`), guardrails (recursive validator, mock-only synthesis `guardrails_service.py:208`), semantic cache (numeric guard), migration `a02e…`, Phase 3 tests in suite. Pipeline coherent (`gateway_service.py:134-210` preflight→cache→provider→validate→record→store; stream `:212-299`) | Merge unconcluded in git index (staged resolutions, no merge commit; Phase 4 untracked). Dead `_check_blocked_topics` still present (`gateway_service.py:58`, zero callers — grep-verified prior pass). |
| B-C1 | Trace worker never started | **Fixed** (carried) | Lifespan `main.py:27-41` start + flush-then-stop (`:30-33`); bounded queue, logged drops, logged persist failures (unchanged) | **New wrinkle this pass:** module-level `asyncio.Queue` binds to the first event loop; under TestClient the queue/worker died with `RuntimeError: Queue is bound to a different event loop` (captured in pytest teardown) — worker is loop-fragile outside a single-loop process. Test still flushes manually (`test_phase4.py:196`). |
| B-MIG | Migrations for Phase 4 tables | **Partially fixed — content correct, execution unproven (Major)** | `56bf736c9b39` rewritten: creates all seven tables with model-matching columns/types/uniques (`uq_prompt_team_name :32`, `uq_prompt_version :51`, `uq_eval_dataset_team_name :65`), FKs, indexes (`:34,53,67,86,110-111,126,142-143`); duplicate `token_budget` add **removed**; chain `…→974c→a02e→56bf` linear by inspection; downgrade drops reverse-ordered (`:146-154`) | **Never executed:** no test runs Alembic (fixtures still `drop_all`/`create_all`, `test_phase4.py:23-24`); fresh-DB correctness by inspection only. CI now has a PG16 service (`ci.yml:16-29`) so a migration test *could* run — none exists. |
| M-T1 | Destructive test fixtures | **Still open (Major)** | `test_phase4.py:21-27` unchanged: `drop_all`/`create_all` via app engine on configured dev `DATABASE_URL`, plus `await engine.dispose()` at teardown (`:27`) — disposing the shared engine poisons later real-DB tests in the same process (contributing cascade in this run's failures, §3) | Scratch/test DB or migration-based setup still needed. |
| C3 | Trace metadata fabricated | **Partially fixed (Major remains)** | Failure emission exists with real latency + `error_category=exc.code` (`api/gateway.py:72-88`); success/agent/stream latency now measured elapsed (`api/gateway.py:90,100`; agent `elapsed_ms`). **Success path still:** `provider=getattr(resp,"provider","mock")`, `cost_inr→0.0`, `cache_hit/fallback→False`, `retry_count=0` (`api/gateway.py:95-103`; agent same pattern) — `ChatCompletionResponse` still has no such attributes, no envelope was added in the merge. Error traces hardcode `provider="gateway"` (`:78`), polluting distribution. Streams emit **no trace** (usage recorded in-gateway ✓, trace absent) | Plumb a routing-metadata envelope out of `GatewayService` (provider/model/latency/cost/cache/fallback/retries measured at the provider loop) consumed by chat+agent+stream emission; emit stream traces at stream end; assert non-default dashboard values. |
| C4 | Trace redaction PAN/Aadhaar | **Partially fixed (minor)** | Patterns now include PAN + Aadhaar (`observability_service.py:23-24`) ✓ truncation retained | Still a separate narrower helper: PAN uppercase-only (`:23`) vs guardrails `[A-Za-z]`; phone India-mobile-only (`:22`) vs guardrails broader forms. Lowercase PAN/intl phones survive in previews. Unify on guardrails patterns. |
| B3 | Eval accuracy clause | **Fixed (clause)** | `expected in content.lower()` only (`eval_runner_service.py:75`) | Test still asserts key presence, never values (`test_phase4.py:154-156`); failure-path still no `EvalRun` row (`status` always `"completed"`, `:159`). |
| D | Refund ordering/idempotency | **Partially fixed** | Ordering retained (LLM before persist). **Idempotency guard added:** existing `(team,order)` row returned before insert (`refund_tools.py:107-116`) — sequential duplicates now return the first row without a second insert | No DB unique constraint on `(team_id, order_id)` (model+migration checked: none) — concurrent duplicates can still both insert. No duplicate-resolve test. Ineligible/missing-order endpoint tests still absent; direct tool tests still eligibility-only. |
| M-typing | mypy red (13 last pass) | **Fixed\*** | System `python -m mypy app --no-incremental` → **Success, 52 files** (verified twice; first run this pass showed 13 errors then clean on re-run — stale incremental cache suspected, final state green). Venv still lacks mypy (`No module named mypy`) despite manifest entry | Install mypy in venv (env rebuild); add mypy step to CI (currently pytest+ruff only). |
| M2b (P3) | Validator depth | **Fixed\*** | Recursive validator + type-aware synthesis (verified rereview2, unchanged): type map + bool guard (`guardrails_service.py:85-106`), enum/properties/items recursion (`:108-126`), synthesis by declared type (`:131-151`) | \*Subset remains: unknown type names unchecked (`:100`), no pattern/min/max/additionalProperties; nested-invalid untested specifically. Minor. |
| M3 (P3) | Cache entity collisions | **Partially fixed** (carried) | Numeric-exact guard intact + test passes (`semantic_cache.py:115,153`) | Non-numeric entities still cosine-only; entries uncapped (carried). |
| A4 | Prompt actor from client | **Still open** | `api/prompts.py:49,89` still `payload.created_by/promoted_by` | Derive from auth (now JWT user exists — use `user.email`). |
| A5 | Variable substitution | **Still open** | No render path (grep: none in prompt_service) | Add render endpoint/service or document registry-only scope. |
| Prompt races | Still open | Max+1 + Python-loop deactivate unchanged; no partial unique index | DB guard for single-active. |
| C5 | Dashboard load-all + quota effective cap | **Still open (minor)** | Load-all unchanged (`observability_service.py:178-181`); quota remaining from DB max only (`:200-203`) | SQL aggregates; `min(db,settings)` remaining. |
| FN002 | Long functions | **Still open (minor)** | audit.py: `run_evaluation` 75 lines, `resolve_refund_case` 84, `create_chat_completion` 80 (new FN002+FN003 from trace-emission accretion) | Extract helpers/context dataclass. |

### Carried Phase-2 evidence items (one line each)

| Item | Status now |
|---|---|
| Migration-from-empty test | **Still open, worsened in a new way:** migration content is now correct (above) but still never executed by any test; fixtures mask schema entirely. |
| Hash-storage read-back assert | **Still open** — real-repo PG test asserts in-memory `hash != raw` only; no SELECT of stored `key_hash`/`key_prefix` (grep: none). |
| CI fail-on-skip + venv mypy | **Still open** — workflow now has PG service + ruff (`ci.yml:16-29,51-52`) and installs the full manifest (mypy available *in CI*) but runs pytest-only with the PG test excluded and no skip guard; local venv still lacks mypy. |
| Breaker HTTP short-circuit/recovery + streaming-error tests | **Still open** — white-box state assert + unit-level recovery only; success-only stream quota test. |
| Generic-500 handler test | **Still open** — handler now logs explicit `exc_info` tuple (`main.py:120-124`), still untested. |

### Exception-focus remainders (one line each)

| Item | Status now |
|---|---|
| Delete log-and-raise (auth/team/eval) | **Partially fixed** — evaluation fixed in `a1c3d40` (audit EX005 now auth+team only); auth/team blocks unchanged. |
| Repository SQLAlchemyError translation | **Still open** — rollback+bare-raise, get-method unguarded (`team_repository.py:15-24,56-58`). |
| Provider parse wrap → `ProviderError(502)` + fallback | **Still open** — `_parse_response` still outside translation tries (Phase 2/3 code unchanged). |
| AppBase handler exc_info-by-status + `exc.code` | **Fixed** — `main.py:70-95` (verified rereview2, unchanged). |
| Generic handler explicit exc_info | **Fixed (code)** — `main.py:120-124`; test still absent. |
| HTTPException reshaping handler | **Still open** — no handler registered; health/eval still default shape. |
| Retry/governance-skip logging | **Still open** — retry silent; governance logger still unused. |

---

## 2. Regression / new findings

**[Blocker] SUITE-RED — venv pytest now fails 15/47 in this environment, and the run attempted a real provider call.** Root causes visible in captured logs: (1) the local environment loads `LLM_MODE=real` at import (the `test_llm_mode_is_mock` assertion itself failed, `test_phase3…:447`), so mock-assuming tests take real paths — `FakeAsyncSession` lacks `execute` for the quota reserve (`quota_service.py:35` AttributeError in `test_gateway…`), and at least one real `GeminiProvider` HTTP call was attempted (httpx 404 to `generativelanguage.googleapis.com`, quota ledger in the dev DB incremented to `used_attempts=2` per SQL logs during the run); (2) lifespan worker queue bound to a closed/different event loop (`RuntimeError: Queue is bound to a different event loop`, observability teardown logs); (3) Phase 4 fixture `engine.dispose()` (`test_phase4.py:27`) poisons the shared engine for later real-DB tests (`test_real_team_repository…` closed-loop failures). CI pins `LLM_MODE=mock` (`ci.yml:18`) so CI is insulated, but the *local* suite — the one the developer runs — is red and env-fragile. Fix: pin mock mode in `conftest` (env/fixtures override before app import), make the trace queue loop-safe (create queue in lifespan, not module scope), and stop disposing the shared engine in fixtures (scratch DB per M-T1). **Do not re-run the suite until the local env is mock-pinned** — this review will not re-run it for the same reason. (Counts vs last pass: 41 passed/0 failed → **32 passed / 15 failed / 0 skipped** of 47 collected.)

**[Major] B-MIG execution still unproven** (content correct — see disposition). The migration file is now right; nothing has ever run it. One scratch-DB upgrade test closes it and simultaneously retires M-T1's `create_all` masking.

**[Major] C3 (carried) success-path trace metadata still fabricated** — unchanged from rereview2 (`api/gateway.py:95-103`); error-path emission (`:72-88`) is the only improvement, with `provider="gateway"` hardcode polluting distribution.

**[Minor] `api/gateway.py:28-107` FN002/FN003** — endpoint grew to 80 lines with duplicated emit blocks; extract `_emit_chat_trace(...)`.

**[Minor] `backend/app/api/auth.py:77,93` E501** — new user-auth code fails the project's own ruff gate (2 long lines); venv `ruff check app tests` is therefore red this pass (was green). Also `scripts/load_test_streaming.py:13` E501 under `ruff check .` (pre-existing script).

**[Minor] New user-auth surface (security-adjacent, uncommitted):** JWT secret falls back to `DATABASE_URL` when `JWT_SECRET` unset (`core/security.py` `_jwt_secret`) — token signing key = DB credentials string; PBKDF2 at 100k iterations called synchronously in async endpoints (event-loop blocking per login/signup); login short-circuits password verification for unknown emails (timing oracle, `auth.py:87`); JWTs authenticate only `/v1/auth/me` — gateway still requires the API key, so the two systems don't compose (dual-auth confusion). Tests: none for auth endpoints found in inventory. Detail belongs to a dedicated auth review once committed; flagged here because it lands on the security surface now.

---

## 3. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status/log` | HEAD `a1c3d40`; merge staged-resolved, no merge commit; Phase 4 + user-auth files untracked |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **32 passed, 15 failed, 0 skipped**, exit 1, 6.56s — failures are env/order-dependent (real-mode leak, queue loop-binding, engine.dispose cascade; see §2 SUITE-RED). **Not re-run** after that discovery. |
| `.venv\Scripts\ruff.exe check app tests` | **FAIL — 2 errors** (E501 `api/auth.py:77,93`, new user-auth code) |
| `.venv\Scripts\ruff.exe check .` | **FAIL — 3 errors** (above + E501 `scripts/load_test_streaming.py:13`) |
| `python -m mypy app` (system, 1.11.0) | **Success: no issues found in 52 source files** (verified twice incl. `--no-incremental`; an earlier incremental run this pass reported 13 stale-cache errors) |
| `.venv\Scripts\python.exe -m mypy app` | Not run — `No module named mypy` in venv |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **26 minor, 0 blocker/major** (56 files): EX005 ×2, FN003 ×5, FN002 ×4, CM-8 banners ×16 |
| Alembic evidence | Chain inspected: `fbcf→7670→974c→a02e→56bf` linear, single head `56bf`; 56bf content matches all 7 Phase 4 models (constraints/indexes/FKs verified line-by-line); **not executed** (no upgrade test; fixtures use `create_all`) |
| `Get-Date` | Not run — shell permission denied; date-level timestamp (2026-12-24, +05:30) |

Mock mode intended; the suite's real-mode leak (above) caused ≥1 outbound Gemini attempt and dev-DB quota increments **by the test run itself** — this review did not set `LLM_MODE=real` and will not re-run pytest until the env is mock-pinned. `.env` never read.

---

## 4. Must-fix-before-Phase-5 vs can-defer

**Must fix (gate still FAIL — smallest first):**
1. **SUITE-RED:** pin mock mode for tests (conftest env override before app import), loop-safe trace queue (create in lifespan), remove `engine.dispose()` from fixtures → venv suite green again with 0 real calls (assert quota ledger unchanged across the run).
2. **B-MIG execution:** scratch-DB `alembic upgrade head` test (asserts all Phase 1–4 tables), replacing `create_all` fixtures; conclude the git merge commit.
3. **C3:** plumb real routing metadata (provider/latency/cost/cache/fallback/retries) gateway→trace for chat+agent+stream; assert non-default dashboard values.
4. **M-typing env:** install mypy in venv (manifest already fixed); fix `auth.py` E501 lines so ruff is green again.
5. **Carried evidence:** hash-storage read-back assert; CI fail-on-skip guard; breaker HTTP short-circuit/recovery + streaming error-path tests.

**Can defer (minors):** M4 INR estimate + overshoot documentation; M5 cache-hit rationale note; M7 warning logs; stream fabricated-token accounting + schema-invalid usage gap; B1 fresh-session SELECT test; M1 two-keys endpoint test; auth double-SELECT; user-auth hardening (JWT secret config, PBKDF2 iterations/blocking, login timing, dual-auth composition — needs its own pass once committed); `call_record` ignore residue; Groq `Any`/stream-`tool_calls`/empty-choices; routing caveats; 403→400s; `DATABASE_URL` SecretStr/singleton/`.env.example` DEBUG; lookup wire-or-drop; EX005 auth/team + FN002/FN003 cleanups; banner comments; masked-prefix/HMAC; Float money; content-parts; shared httpx; `X-Request-ID` sanitisation; statement timeout; fake-clock breaker test; generic-500 test; prompt actor/substitution/races; dashboard SQL aggregation; refund DB idempotency constraint + scenario tests; eval accuracy-value asserts + failure-row policy; trace-redaction unification (C4 remainder).

---

## 5. Appendix

**Files reviewed:** baseline `docs/reviews/code-review-2026-12-24-upto-phase4-rereview.md`; git status/log/diff vs `0fe83fa`/`a1c3d40`; merged `api/gateway.py`, `main.py`, `core/exceptions.py`; `services/{gateway_service,governance_service,guardrails_service,semantic_cache,observability_service,eval_runner_service,refund_agent_service,refund_tools,prompt_service,authentication}.py`; models/schemas for prompt/eval/trace/refund/user; migrations `a02e…` + `56bf…` + `a5ced…` (users, uncommitted); `api/auth.py` + `core/security.py` (uncommitted user-auth); `tests/test_phase4.py` (fixtures/new tests), Phase 3 test file inventory; `docs/architecture/data-flow.md`; `.github/workflows/ci.yml`, `pyproject.toml`, `requirements.txt`. Phases 1–3 rows regression-checked via suite + greps.

Deferred (not audited): Phase 5–6 — not specified / upcoming.

**Carryover one-liners:** migration-from-empty — still open (content fixed, execution unproven, chain verified by inspection); hash-storage read-back — still open; CI fail-on-skip + venv mypy — still open (workflow unchanged; mypy in manifest, absent in venv); breaker-HTTP/streaming-error tests — still open. Exception-focus: evaluation de-logged ✓ fixed; AppBase/generic handlers ✓ fixed; auth/team log-and-raise, repository translation, provider parse wrap, HTTPException reshaping, retry/governance-skip logging — still open.

**Unverifiable in this run:** `alembic upgrade head` execution (content proven, run not executed — and deliberately not attempted against the dev DB by this review); branch/stash state (`git branch`/`git stash list` shell-denied); CI execution (inspected only); trace persistence through the worker against a real DB in-app (lifespan code inspected; tests still flush manually); whether the local `.env` truly carries `LLM_MODE=real` (never read — inferred solely from suite behaviour: real-mode reserve path taken, `test_llm_mode_is_mock` failed, Gemini HTTP 404 attempted, dev-DB quota incremented); exact clock time (Get-Date denied); merge conclusion (index staged, no merge commit at HEAD `a1c3d40`).

### Addendum — 2026-12-24 (+05:30, time unavailable)

Eleventh-pass summary: REG-1 and B-C1 remain closed after the merge (Phase 3 restored/committed/wired with no duplication — legacy `_check_blocked_topics` is dead code; worker lifespan-wired with drain-on-shutdown), and M2a/M3-numeric/B3-clause/C4-patterns/D-ordering fixes all verified in code with passing tests. B-MIG's migration *content* is now correct (all seven Phase 4 tables, linear chain, duplicate removed) but has still never been executed — fixtures continue to mask schema with `create_all` on the dev DB (M-T1), so the blocker downgrades to Major-evidence. C3 success-path metadata is still fabricated `getattr` defaults (failure emission + measured latency are the only gains), D idempotency is a query guard without a DB constraint or duplicate test, and mypy is green on the system interpreter while the venv still lacks the tool. The suite itself is currently **red in this environment (32 passed / 15 failed)** because the local env loads real mode at import — cascading into quota-reserve attempts against fakes, a real Gemini HTTP call, and a dev-DB quota increment during the test run, compounded by the loop-bound trace queue and fixture `engine.dispose()`. Counts: Phase 3 Done 18 / Partial 3 (restored); Phase 4 Done 15 / Partial 15; cumulative Done 47 / Partial 39 / Missing 0 / Untested 3 of 89.

**Gate decision: ❌ FAIL — Phase 5 must not start until the suite is green-and-mock-pinned in the venv (SUITE-RED), the migration is execution-proven (B-MIG test), trace metadata is plumbed for real (C3), and the carried evidence items in §4 are closed; REG-1/B-C1/M2a/M3-numeric themselves are done.**
