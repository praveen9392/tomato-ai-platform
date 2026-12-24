> Last updated: 2026-12-24 (+05:30) — clock time unavailable (`Get-Date` shell permission-denied; date-level timestamp only)

# Re-Review 2 — Tomato AI Platform — Up to Phase 4 (eleventh pass, Phase 4 fix verification)

**Scope:** Cumulative Phases 1–4; Phase 4 fixes verified, Phase 3 restoration checked, Phases 1–2 regression on touched paths; Phases 5–6 deferred. Baseline: `docs/reviews/code-review-2026-12-24-upto-phase4-rereview.md` (§4 must-fixes). Git: HEAD `a1c3d40` (Phase 3 committed); Phase 4 merge **in progress** — index shows staged `M` for `api/gateway.py`, `core/exceptions.py`, `main.py`, `models/__init__.py` (previous `UU`/`MM` resolved in content, no conflict markers, suite green) with Phase 4 files still untracked and no merge commit yet. `git branch`/`git stash list` shell commands were permission-denied this session (branch/stash state unverifiable beyond log/status). Mock mode only; **0 real provider calls**; `.env` never read.

**Gate: ❌ FAIL — Phase 5 must not start yet (narrow, evidence/tooling).** REG-1 and B-C1 are closed: Phase 3 is restored, committed, and wired (no duplicated blocked-topic logic — legacy `_check_blocked_topics` is dead code, see §2), and the trace worker now starts via lifespan with drain-on-shutdown. B-MIG's migration *content* is now correct (all seven Phase 4 tables, linear chain, no duplicate column) but has never been executed — tests still build schema via `create_all`/`drop_all` on the dev DB, and CI cannot run them. C3 trace metadata on the success path is still fabricated `getattr` defaults, and mypy is red (13 errors; venv still lacks mypy).

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 (carry-forward) | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 (carry-forward) | 9 | 10 | 0 | 0 | 19 | 47% |
| Phase 3 (restored) | 18 | 3 | 0 | 0 | 21 | 86% |
| Phase 4 (rereview → now) | 15 | 15 | 0 | 0 | 30 | 50% |
| **Total** | **47** | **39** | **0** | **3** | **89** | **53%** |

Tooling: venv pytest **41 passed, 0 skipped**; ruff green both scopes; mypy **FAIL — 13 errors (system), not installed (venv)**; audit.py 26 minors.

---

## 1. Disposition table

| ID | Finding | Status now | Fresh evidence (file:line / test / tool) | Remaining gap |
|---|---|---|---|---|
| REG-1 | Phase 3 missing from disk | **Fixed** | Restored at `a1c3d40` and merged into the working tree: governance (commit `:124`, token estimate `:77-81`), guardrails (recursive validator `:95-128`, mock-only synthesis guard `:208`, tool-args redaction `:39-52`), semantic cache (params signature + numeric guard), migration `a02e…`, Phase 3 tests. Gateway pipeline coherent end-to-end (`gateway_service.py:134-210` preflight→cache→provider/quota→validate/repair→record-commit→store; stream parity `:212-299`). No duplicated live blocked-topic logic: stream uses shared `_preflight_governance` (`:222`); legacy `_check_blocked_topics` (`:58-68`) now has **zero callers** (grep) — dead code, not duplication | Finish the merge commit (index still shows staged mods + untracked Phase 4 files) and delete the dead `_check_blocked_topics`. Restored state = rereview2 state (Done 17/Partial 4 then; validator deepened since → Done 18/Partial 3 now). |
| B-C1 | Trace worker never started | **Fixed\*** | Lifespan in `main.py:27-41`: `start_trace_worker()` on boot (`:30`), shutdown `flush_traces()` then `stop_trace_worker()` (`:32-33`) — drain-before-cancel ✓. Bounded queue (1000) with logged drop (`observability_service.py:57,98-99`); worker persist failures `logger.exception` + loop survives (`:128-133`); per-event session+commit (`:102-122`) | \*No test proves persistence *without* manual `flush_traces()` (observability test still flushes manually, `test_phase4.py:196`, and manually drains the queue first `:177-179` — racing the now-running worker). Emission coverage improved (failure path now emits, see C3) but streams still emit nothing. |
| B-MIG | No/broken migrations for Phase 4 tables | **Partially fixed — content correct, execution unproven (Major)** | `56bf736c9b39` rewritten: creates all seven tables with models-matching columns/types/unique constraints (`uq_prompt_team_name :32`, `uq_prompt_version :51`, `uq_eval_dataset_team_name :65`), FKs, indexes (`:34,53,67,86,110-111,126,142-143`); duplicate `token_budget` add **removed**; chain linear `…→974c→a02e→56bf` (single head by inspection); downgrade drops in FK-safe reverse order (`:146-154`) | **Never executed:** no test runs `alembic upgrade` (fixtures still `drop_all`/`create_all`, `test_phase4.py:23-24`); fresh-DB correctness is by inspection only. CI has no PG service and Phase 4 tests would fail there (see M-T1). |
| M-T1 | Destructive test fixtures on dev DB | **Still open (Major)** | `test_phase4.py:21-27` unchanged: `engine.begin()` + `drop_all`/`create_all` on the configured `DATABASE_URL` | Scratch/test DB (or migration-based setup per B-MIG) still needed; CI compatibility still broken for these tests (no PG service in `ci.yml`). |
| C3 | Trace metadata fabricated | **Partially fixed (Major remains)** | Failure emission added: `api/gateway.py:72-88` catches `AppBaseException`, emits with measured `latency_ms`, `status="error"`, `error_category=exc.code` ✓. Success latency now measured (`:62,90,100`); agent latency measured (`refund_agent_service.py`, `elapsed_ms`). Stream usage recording unchanged (Phase 3) | Success path still `getattr(resp, "provider"/"cost_inr"/"cache_hit"/"fallback_used", defaults)` + `retry_count=0` (`api/gateway.py:95-103`, agent `:68-80`): provider always `"mock"`, cost/latency-from-gateway still 0 on success (latency now real via elapsed — that field is fixed), cache/fallback always False. Error traces hardcode `provider="gateway"` (`:78`), polluting provider distribution. Streams emit **no trace at all**. No envelope plumbed from `GatewayService`. Dashboard values remain mostly constants. |
| C4 | Trace redaction (PAN/Aadhaar) | **Partially fixed (minor)** | Patterns now include PAN + Aadhaar (`observability_service.py:23-24`) ✓; still a separate helper (not unified with guardrails): PAN uppercase-only (`:23` `[A-Z]{5}…` vs guardrails `[A-Za-z]`), phone India-mobile-only (`:22` `[6-9]\d{9}` vs guardrails broader forms) — lowercase PAN / intl phones survive in previews. No PAN/Aadhaar assert in observability test (email/phone/key only, `test_phase4.py:177-186`). Truncation retained (`:35`) | Unify on guardrails patterns; add PAN/Aadhaar/lowercase-PAN preview asserts. |
| B3 | Eval accuracy (`expected in rendered`) | **Fixed (clause); still weak test** | Clause removed: pass iff `expected in content.lower()` (`eval_runner_service.py:75`) ✓. Latency honestly measured (`:63-70`); cost flat 0.05 ₹/1K documented by constant (`:13,81`) | Test still asserts key presence only (`test_phase4.py:154-156`), never accuracy values — with mock echo, accuracy remains a weak signal (inherent). Failure path: exceptions propagate with **no `EvalRun` row** (`status` always `"completed"`, `:159`) — no-row-on-failure policy unstated/untested. |
| D | Refund ordering + idempotency | **Partially fixed** | Ordering retained (LLM before persist, `refund_agent_service.py:46-62` ✓). **Idempotency guard added:** `create_refund_request` returns existing `(team, order)` row if present (`refund_tools.py:107-116`) | No DB unique constraint on `(team_id, order_id)` (model+migration have none) — concurrent duplicate resolves can still both insert. No duplicate-resolve test. Ineligible/missing-order endpoint tests still absent; `get_order`/`get_refund_policy`/`create_refund_request` still lack direct unit tests; substring reason edge (`refund_tools.py:78`) unchanged. |
| M-typing | mypy red (28 → 13) | **Partially fixed (Major remains)** | System mypy: **13 errors in 7 files** (was 28): remaining `team_id` str-vs-UUID at service boundaries (`eval_runner_service:123,126`, `api/prompts:60,71`, `api/observability:55,66`, `api/eval_runner:48,100,126`), `float/int(object)` casts (`eval_runner:149`, `refund_agent:24`, `refund_tools:67` wrong-code ignore), `observability:84` object→UUID. `_to_version_response` errors gone (typed now — `api/prompts.py` no longer in list beyond team_id). Venv: `No module named mypy` (manifest lists it; env not rebuilt) | Annotate `team_id: UUID` in prompt/eval services+APIs, type metrics dicts/casts at boundaries; install mypy in venv. Runtime unaffected. |
| A4 | Prompt actor from client payload | **Still open** | `api/prompts.py:49,89` still pass `payload.created_by/promoted_by`; schemas unchanged | Derive actor server-side from auth (team/key). |
| A5 | Variable substitution | **Still open** | No render/resolve anywhere (grep in prompt_service: none; eval hardcodes `{{input}}`) | Add render path or explicit registry-only documentation. |
| Prompt races | Still open | Max+1 allocation + Python-loop deactivate unchanged (`prompt_service.py:32-46,72-88`); no partial unique index in model/migration | Partial unique index on active / row lock. |
| C5 | Dashboard load-all + quota effective cap | **Still open (minor)** | `get_dashboard_metrics` still loads all team traces (`observability_service.py:178-181` — unchanged); quota remaining from DB row max only (`:200-203`) vs enforcement `min(db,settings)` | SQL aggregates; effective-cap remaining. |
| FN002 long functions | Still open (minor) | audit.py: `run_evaluation` 73 lines, `resolve_refund_case` 84 lines (grew), `create_chat_completion` 80 lines (new, FN002+FN003) | Extract helpers per §2. |

### Carried Phase-2 evidence items (one line each)

| Item | Status now |
|---|---|
| Migration-from-empty test | **Still open** — no test executes Alembic (fixtures use `create_all`); CI excludes the earlier real-PG test and defines no PG service for the Phase 4 fixtures. |
| Hash-storage read-back assert | **Still open** — real-repo PG test asserts in-memory `hash != raw` only; no SELECT of stored `key_hash`/`key_prefix` (grep: none). |
| CI fail-on-skip + venv mypy | **Still open** — `ci.yml` unchanged (pytest-only, PG test excluded, no skip guard, no ruff/mypy steps); venv still lacks mypy despite manifest entry. Superseded in part by mypy-red (13 errors) — CI doesn't run mypy at all. |
| Breaker HTTP short-circuit/recovery behavioural asserts | **Still open** — white-box `state=="open"` only; recovery unit-level only. |
| Streaming-quota error-path completion test | **Still open** — success-path test only (prior pass). |
| Generic-500 handler test | **Still open** — handler now logs explicit `exc_info` (`main.py:120-124`) but no test exercises it. |

### Exception-focus remainders (one line each)

| Item | Status now |
|---|---|
| Delete log-and-raise (auth/team/eval) | **Partially fixed** — evaluation fixed in `a1c3d40` (audit EX005 now auth+team only); auth/team sites unchanged (`authentication.py:32`, `team_service.py:38` + AppBase branches). |
| Repository SQLAlchemyError translation | **Still open** — `team_repository.py:56-58` rollback+bare-raise, get-method unguarded. |
| Provider parse wrap → `ProviderError(502)` + fallback | **Still open** — `_parse_response` still outside translation tries (unchanged Phase 2/3 code). |
| AppBase handler exc_info-by-status + `exc.code` | **Fixed** — `main.py:70-95` (≥500 error+exc_info, `error=exc.code`). |
| Generic handler explicit exc_info | **Fixed** — `main.py:120-124` explicit tuple (test still absent). |
| HTTPException reshaping handler | **Still open** — no handler registered; health/eval still default shape. |
| Retry/governance-skip logging | **Still open** — retry silent (`resilience.py:77-82` unchanged); governance skips silent (logger unused). |

---

## 2. Regression / new findings

No Blockers. No Phase 1–3 behavioural regressions (41-test suite green; quota/cache/auth/routing/chaos paths unchanged in substance). Merge hygiene: content resolved and staged, but **no merge commit yet** and Phase 4 files untracked — finish the merge before branching further (process Minor).

**[Major] C3 (carried, narrowed) `api/gateway.py:91-106` — success-path trace metadata still fabricated; failure-path emission now exists but mislabels provider.** Failure traces carry real latency + `error_category=exc.code` ✓, but `provider="gateway"` (`:78`) pollutes provider distribution, success traces still default provider=`"mock"`/cost 0/cache False/fallback False/retry 0 via `getattr` on a plain response, and streams emit no trace at all. Dashboard p50 now reflects real elapsed times on emitted rows, but spend/cache/error-rate/provider-distribution remain constants quotients. Fix as before: gateway result envelope + emission on stream end/error.

**[Minor] `api/gateway.py:61-107` — endpoint now 80 lines with duplicated emit blocks (FN002).** Extract `_emit_chat_trace(...)` used by both success and failure branches (also the natural seam for the C3 envelope).

**[Minor] `services/refund_tools.py:107-116` — idempotency is check-then-insert without a DB constraint.** Two concurrent resolves can still duplicate (both pass the SELECT). Add `UniqueConstraint("team_id","order_id")` on `refund_requests` (model + migration) and treat integrity-race losers as "return existing".

**[Minor] `tests/test_phase4.py:177-196` — observability test races the now-running worker** (manual queue drain + `flush_traces()` while lifespan worker also consumes). Poll metrics/DB with a deadline instead of draining by hand.

**[Minor] `app/services/eval_runner_service.py:159`** — `status` always `"completed"`; a mid-run exception leaves no row and no failure record (same as prior pass). Persist the run row first with `status="running"`, flip to completed/failed in a finally-style update, or document no-row-on-failure.

---

## 3. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status/log` | HEAD `a1c3d40`; merge in progress (staged resolutions, no merge commit); Phase 4 files untracked. (`git branch`/`git stash list` shell commands permission-denied — branch/stash state unverifiable this pass beyond log.) |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **41 passed, 0 skipped**, 1 warning, exit 0, 1.51s |
| `python -m pytest -q` (system Python) | Not re-run (venv authoritative) |
| `.venv\Scripts\ruff.exe check app tests` / `ruff check .` | **All checks passed!** (both scopes) |
| `python -m mypy app` (system, 1.11.0, `[tool.mypy]`+pydantic) | **FAIL — 13 errors in 7 files** (team_id UUID mismatches, `float/int(object)` casts, observability `team_id: object`) |
| `.venv\Scripts\python.exe -m mypy app` | Not run — `No module named mypy` in venv (manifest lists `mypy>=1.11.0`; env not rebuilt) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **26 minor, 0 blocker/major** (56 files): EX005 ×2, FN003 ×5 (incl. new endpoint), FN002 ×3, CM-8 banners ×16 |
| Alembic evidence | Chain by inspection: `fbcf→7670→974c→a02e→56bf` linear, single head `56bf`; 56bf creates all 7 Phase 4 tables matching models (constraints/indexes/FKs verified line-by-line); **not executed** (no upgrade test; fixtures use `create_all`) |
| `Get-Date` | Not run — shell permission denied; date-level timestamp (2026-12-24, +05:30) |

Mock mode only; 0 real provider calls by this review; `.env` never read.

---

## 4. Must-fix-before-Phase-5 vs can-defer

**Must fix (gate still FAIL — smallest first):**
1. **Migration execution proof:** add an upgrade-from-empty test (scratch DB: `alembic upgrade head` → assert all Phase 1–4 tables → downgrade base), replace `drop_all`/`create_all` fixtures with it, and give CI a PG service (or explicitly exclude PG-backed tests with reason in workflow comments).
2. **C3:** plumb real routing metadata (provider/latency/cost/cache/fallback/retries) from gateway → both emit sites + agent + stream; assert non-default dashboard values.
3. **M-typing:** clear the 13 mypy errors (UUID annotations, typed casts); install mypy in the venv; add fail-on-skip guard to CI.
4. **Carried evidence:** hash-storage read-back assert; breaker HTTP short-circuit/recovery behavioural test; streaming error-path completion test; generic-500 handler test.

**Can defer (minors):** M4 INR estimate + overshoot documentation; M5 cache-hit rationale note; M7 warning logs; stream fabricated-token accounting + schema-invalid usage gap; B1 fresh-session SELECT test; M1 two-keys endpoint test; auth double-SELECT; `call_record` ignore residue; Groq `Any`/stream-`tool_calls`/empty-choices; routing caveats; 403→400s; `DATABASE_URL` SecretStr/singleton/`.env.example` DEBUG; lookup wire-or-drop; EX005 auth/team + FN002/FN003 cleanups; banner comments; masked-prefix/HMAC; Float money; content-parts; shared httpx; `X-Request-ID` sanitisation; statement timeout; fake-clock breaker test; prompt actor-from-auth (A4), substitution API (A5), prompt races; dashboard SQL aggregation; refund idempotency DB constraint + scenario tests (D remainder); eval accuracy-value asserts + failure-row policy (B3 remainder); trace redaction unification (C4 remainder).

---

## 5. Appendix

**Files reviewed:** baseline `docs/reviews/code-review-2026-12-24-upto-phase4-rereview.md`; git status/log/diff vs `0fe83fa`/`a1c3d40`; merged `api/gateway.py`, `main.py`, `core/exceptions.py`, `services/gateway_service.py` (130-299), `services/{governance,guardrails,semantic_cache,observability,eval_runner,refund_agent,refund_tools,prompt_service,authentication}.py` (current), `alembic/versions/{a02e…,56bf…}`, `tests/test_phase4.py` (fixtures/new tests), `docs/architecture/data-flow.md`, `.github/workflows/ci.yml`, `pyproject.toml`, `requirements.txt`. Phases 1–3 rows regression-checked via suite + greps.

Deferred (not audited): Phase 5–6 — not specified / upcoming.

**Carryover one-liners:** migration-from-empty — still open (content fixed, execution unproven, chain verified by inspection); hash-storage read-back — still open; CI fail-on-skip + venv mypy — still open (workflow unchanged; mypy in manifest, absent in venv); breaker-HTTP/streaming-error tests — still open. Exception-focus: evaluation de-logged ✓ fixed; AppBase/generic handlers ✓ fixed; auth/team log-and-raise, repository translation, provider parse wrap, HTTPException reshaping, retry/governance logging — still open.

**Unverifiable in this run:** `alembic upgrade head` execution (chain proven by inspection only — duplicate-column fix confirmed in content, fresh-DB run not executed by this review); branch/stash state (`git branch`/`git stash list` shell-denied); CI execution (inspected only); trace persistence through the worker against a real DB in-app (lifespan code inspected; tests still flush manually); exact clock time (Get-Date denied); merge conclusion (index staged, no merge commit at HEAD `a1c3d40`).

### Addendum — 2026-12-24 (+05:30, time unavailable)

Eleventh-pass summary: the merge restored Phase 3 in full (committed `a1c3d40`, wired preflight/cache/validate/record pipeline, suite grew to 41 green) and closed B-C1 (lifespan worker with drain-on-shutdown), M2a (mock-only synthesis, real-mode 422 test), M3-numeric (exact numeric-tuple guard + 123/124 miss test), B3's accuracy clause, D's ordering (LLM before persist + existing-row idempotency guard), and C4's PAN/Aadhaar patterns. What remains gate-blocking is narrow: the rewritten migration is correct by inspection but **never executed** (fixtures still `create_all` on the dev DB, CI has no PG service), success-path trace metadata is still `getattr` defaults, mypy is red (13 errors, venv lacks the tool), and four carried evidence items (hash read-back, CI fail-on-skip, breaker-HTTP, streaming-error) are untouched. Exception-focus: evaluation de-logged and both `main.py` handlers fixed; auth/team log-and-raise, repository translation, parse wrap, and HTTPException reshaping remain. Counts: Phase 3 Done 18 / Partial 3 (restored); Phase 4 Done 15 / Partial 15; cumulative Done 47 / Partial 39 / Missing 0 / Untested 3 of 89.

**Gate decision: ❌ FAIL — Phase 5 must not start until the migration is execution-proven (B-MIG test), trace metadata is plumbed for real (C3), mypy is green in one env, and the carried evidence items in §4 are closed; REG-1, B-C1, M2a, and M3-numeric are done.**
