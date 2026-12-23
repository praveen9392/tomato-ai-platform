> Last updated: 2026-12-23 (+05:30) — clock time unavailable (`Get-Date` shell permission-denied; date-level timestamp only)

# Re-Review — Tomato AI Platform — Up to Phase 3 (seventh pass, Phase 3 fix verification)

**Scope:** Cumulative Phases 1–3; Phase 3 fixes verified item-by-item, Phases 1–2 regression-checked on touched paths; Phases 4–6 deferred. Baseline: `docs/reviews/code-review-2026-12-23-upto-phase3.md` (B1/B2 Blockers, M1–M7 Majors, §5 must-fix order). Git: HEAD still `0fe83fa` (Phase 2 merged; Phase 3 **still uncommitted** — 8 tracked files modified incl. `authentication.py`, plus untracked Phase 3 services/migration/tests). Mock mode only; **0 real provider calls** (one test monkeypatches `LLM_MODE="real"` in-process with mocked quota — inspected, not set by this review); `.env` never read.

**Gate: ❌ FAIL — Phase 4 must not start yet (narrow).** Both Blockers are genuinely fixed in code and tested (usage commits; streaming now runs the shared governance pre-flight). The gate fails on two contained Majors in the *fix itself* (real-mode repair synthesis disguises synthetic content as a provider response; cache entity-collision risk unmitigated/untested) plus the carried Phase-2 evidence items, which remain open. No other regressions found.

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 (carry-forward) | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 (carry-forward) | 9 | 10 | 0 | 0 | 19 | 47% |
| Phase 3 (baseline → now) | 6 → **15** | 15 → **6** | 0 | 0 | 21 | 71% |
| **Total** | **29** | **27** | **0** | **3** | **59** | **49%** |

Tooling: venv pytest **39 passed, 0 skipped** (4 new tests); ruff green both scopes; mypy green (system); audit.py 23 minors, 0 blocker/major.

---

## 1. Disposition table (baseline Phase 3 report IDs)

| ID | Finding | Status now | Fresh evidence (file:line / test) | Remaining gap |
|---|---|---|---|---|
| B1 | Usage flush-without-commit → budgets inert, usage lost | **Fixed** (code + regression test) | `governance_service.py:123-124` now `db.add` + `await db.commit()`; new `test_record_usage_commits_to_db` (`test_phase3…:451-469`, passed in venv) asserts commit awaited; ordering sound — real-mode quota `complete_attempt` commits inside `_invoke_provider` (`gateway_service.py:120-131`) *before* `record_usage`, so the later usage commit does not clobber quota rows; mock mode needs no prior commit | Test is still mock-level (MagicMock session asserting the commit call, not a fresh-session SELECT) — it guards the line well, but no real-session persistence proof exists. Minor. Also: schema-invalid responses raise before `record_usage` (`gateway_service.py:185-198`), so those tokens go unrecorded (minor). |
| B2 | Streaming bypasses Phase 3 pipeline (PII/RPM/budget/usage) | **Fixed\*** | Shared `_preflight_governance` (`gateway_service.py:134-149`: blocked → redact → budget-with-estimate → RPM) now called by both paths (`:161`, `:222`); `prepare_stream` returns the sanitized copy (`:220,250`) and the API streams **that** copy (`api/gateway.py:36-54`); stream-end usage recorded with committed `record_usage` (`gateway_service.py:274-289`); new `test_stream_redacts_pii_and_enforces_rpm` (`:473-497`, passed) asserts provider-bound content redacted + second-request RPM 429 in-stream preflight | \*Stream tokens are fabricated (`completion_tokens = chunk_count`, `:278`; prompt = word count `:275-277`) — provider-reported stream usage is discarded by the fake-stream adapters and never captured. Streams still skip cache and schema validation entirely (behavioural choice, undocumented — Minor). Stream error-path completion (`gateway_service.py:290-298`) exists in code, untested. |
| M1 | Per-key RPM wired per-team; usage `api_key_id` always None | **Fixed** (code) | Auth now resolves the key id: `authentication.py:49-51` (`request.state.api_key_id`); API passes it on both paths (`api/gateway.py:34,42,52,63`); limiter bucket `str(api_key_id or team.id)` (`gateway_service.py:146-148`); `record_usage(api_key_id=…)` both paths (`:191,282`). Fallback to team bucket if lookup yields None is safe | No two-keys-same-team endpoint test (limiter unit test + wiring inspection only). Auth does a second per-request `SELECT APIKey.id` query (`authentication.py:50`) duplicating the repo lookup — minor perf/clean. |
| M2 | Repair dead (mock text never valid) + subset validator | **Partially fixed — new Major in the fix** | Repair can now succeed: synthesis for the builtin mock (`guardrails_service.py:146-155`) + `test_json_repair_succeeds_with_builtin_mock_provider` (`:501-515`, passed, uses the real `MockProvider` unmonkeypatched for the repair call). Exactly one attempt + clear 422 preserved (`:156-159`); invalid-twice test still passes. No real call in repair (mock/synthesis only) ✓ | **(a) Real-mode disguise:** synthesized `{"field":"repaired"}` content is substituted into the *real provider's* response (same id/model/usage, `:161`) with no marker — plan §1.2 forbids disguising mock/synthetic content as a real provider response. **(b)** Validator still subset-only (`:84-113`: top-level type + `required` presence; nested types/enums unchecked; synthesis fills strings regardless of declared field types). Restricted to object+required at present. |
| M3 | Cache key blind to tools/params; entity collisions | **Partially fixed** | `_params_signature` now includes temperature/tools/tool_choice/response_format (`semantic_cache.py:52-59`), enforced in lookup (`:116`); `test_cache_key_separates_response_format` (`:518-540`, passed). Hit-after-validation ordering preserved (store after validate, `gateway_service.py:185-200`) so schema-safe hits hold | Near-duplicate different-entity prompts (`order 123` vs `124`) still untested and unmitigated — trigram hashing at 0.85 default almost certainly collides; no numeric-token guard. Unbounded per-team entries still uncapped (`semantic_cache.py:147`, prune-expired only). |
| M4 | Budget check-then-act, no in-flight estimate | **Partially fixed** | Estimate added: `check_team_budgets(…, estimated_tokens)` with projected>`budget` rejection (`governance_service.py:58-81`), estimate = sanitized prompt word count (`gateway_service.py:144-145`), shared by both paths via pre-flight | INR side still has no estimate (`:83-87` used-only) — an INR-crossing request is admitted. Concurrency overshoot (no lock/reservation) remains and is undocumented. Estimate is word-count (undercounts code/numbers). |
| M5 | Pipeline ordering (RPM-before-budget; cache after governance) | **Partially fixed** | RPM now recorded **after** budget check (`gateway_service.py:145-148` in `_preflight_governance`) — budget-rejected requests no longer burn RPM ✓ | Cache lookup still sits after all governance (`:164-167`): hits consume RPM slots and require budget headroom; hit returns with no usage row. Ordering rationale still undocumented in code. |
| M6 | PII format gaps (5-5 phone, lowercase PAN, tool args) | **Fixed** (code) | Phone gained `\d{5}[\s-]\d{5}` alternative (`guardrails_service.py:13-16`); PAN case-insensitive `[A-Za-z]` (`:11`); recursive tool-args redaction with invalid-JSON fallback (`:28-51`). Stream test asserts `+91 98765 43210` and `abcde1234f` redacted pre-provider (`:487-494`, passed) | Tool-args redaction has no dedicated test (code-inspected only). Over-redaction (any 12-digit run → Aadhaar) is safe-direction. |
| M7 | Governance silently fails open by isinstance | **Partially fixed** | Guards are now explicit-None (`governance_service.py:64,103`) instead of type-checks; no-op only for genuinely-absent session (tests) — in-app session is always real | Still **silent**: no warning log on the skip paths (`logger` defined `:14`, never used — grep `logger.` in file: none), and non-UUID `team_id` still returns silently (`:66-67,105-106`). Miswiring remains invisible except by absence of rows. |
| T2 (INR) / T6 (cost labelling) | INR estimate; mock rates | **Still open (minor)** | Unchanged: INR check used-only (`governance_service.py:83-87`); cost table still applies real rates to gemini/groq-named mocks (`:17-22`, `is_simulated` label correct `:108`) | Fold INR estimate into M4 fix; use mock rate when `LLM_MODE=="mock"`. |
| T12 (validator depth) | Subset validation | **Still open** | `guardrails_service.py:84-113` unchanged (see M2) | Adopt `jsonschema` or document/test the subset explicitly. |
| A6 (repair acceptance) | One repair → success or clear 422 | **Partially fixed** | Success path now proven with builtin mock (`:501-515`); failure path proven (`:411-437`) | Real-mode disguise (M2a) + subset validator (M2b) keep it Partial. |

### Minors disposition (grouped)

| Minor | Now |
|---|---|
| Banner comments CM-8 ×16 in Phase 3 test file | **Still open** — audit.py lists all 16 (lines 110-443). |
| Cache metrics global / under `/v1` | **Still open** — `api/gateway.py:67-74` unchanged (`_ = team`, platform-wide counts). |
| Mock cost rates at real prices | **Still open** (above). |
| `call_record` typing | **Mostly fixed** — stream param now `RealProviderCall \| None` (`gateway_service.py:259`); one stale `# type: ignore` remains on the error path (`:295`). |
| Groq `Any` / stream `tool_calls` / non-stream empty choices | **Still open** — `groq.py:66-94` Any parser; stream delta content-only (`:148-170`); non-stream empty-choices still returns vacuous 200 (`:136`, guard only in stream `:145-146`). |
| Chaos/policy 403→400 | **Still open** (`gateway_service.py:75`, `routing_service.py:53`). |
| `DATABASE_URL: str`, settings singleton, `.env.example DEBUG=true` | **Still open** (`config.py:16,54`; example `:3`). |
| Lookup dead schema | **Still open** (unchanged). |
| EX005 log-and-raise ×3; FN002/FN003 | **Still open, FN003 grew** — audit.py: EX005 (`evaluation.py:46`, `authentication.py:32`, `team_service.py:38`), FN003 ×4 (`api/gateway.py:24`, `gateway_service.py:151,212,253`); FN002 (long function) resolved by `_preflight_governance` extraction. |
| Masked prefix / HMAC; Float money; content-parts; shared httpx client; X-Request-ID sanitisation; statement timeout; fake-clock breaker test; generic-500 test | **Still open** (grep-verified unchanged; `main.py:33` raw header, `security.py:7,14`, `team.py:23`). |
| Stream token accounting (new) | **Minor (new)** — fabricated chunk-count tokens (`gateway_service.py:275-288`); also schema-invalid non-stream responses record no usage (raise before `record_usage`). |

### Regression pass (Phases 1–2 touched paths)

No regressions found. Quota reserve-before-send intact both paths (`gateway_service.py:99-132,225-249`) with completions; mock factory + explicit models intact; Gemini header key/alias/guarded decode intact; no-real-fallback (`:205-206`) and retries=0 real intact; chaos both paths (preflight-shared validation, `:223`); routing catalog + policy tests pass; health-ready, settings-validation, validation-no-echo, auth valid/invalid tests all pass in the 39-test venv run. One interaction to note: `_preflight_governance` runs RPM/budget even for chaos-simulated failures (chaos validated *after* preflight, `:161-163`) — chaos requests consume RPM/budget-check slots; harmless in tests, worth knowing for chaos drills.

**Carried Phase-2 evidence items (one line each):** migration-from-empty — still open (real-PG repo test exists from last pass but runs no Alembic upgrade; CI excludes it); hash-storage read-back — still open; CI/fail-on-skip + venv mypy — partially closed (workflow provisioned & green locally, but no fail-on-skip guard and venv still lacks mypy despite manifest fix); breaker-HTTP/streaming-error behavioural tests — still open (white-box state assert; success-only stream quota test).

---

## 2. Regression / new findings

No Blockers. No Phase 1–2 regressions.

**[Major] M2a (plan §1.2) `app/services/guardrails_service.py:146-161` — synthesized repair content is returned under the real provider's response identity.** When the builtin-mock repair text fails validation, the code fabricates `{required_field: "repaired"}` and substitutes it into the original response (`response.choices[0].message.content = repaired_content`, `:161`) — in real mode the client receives synthetic content dressed as the upstream provider's answer (same `id`/`model`/`usage`), exactly the disguise §1.2 prohibits for mock fallbacks. Fix: only synthesize in mock mode; in real mode raise `OutputValidationError` (or annotate provenance the client can see), e.g.:
```python
if not is_repaired_valid:
    if settings.LLM_MODE == "mock" and repaired_content and repaired_content.startswith("[mock:"):
        repaired_content = json.dumps({f: "repaired" for f in (schema.get("required") or [])})
        is_repaired_valid, repair_error = validate_json_response(repaired_content, response_format)
    if not is_repaired_valid:
        raise OutputValidationError(...)
```

**[Minor] `app/services/gateway_service.py:275-288` — stream usage tokens are fabricated** (`completion_tokens = chunk_count`). Persisted and labelled simulated in mock mode, but in real mode these estimates feed budget sums as if measured. Prefer capturing adapter-reported usage (fake-stream adapters compute a full completion internally — surface it) or record stream usage as estimates explicitly (e.g. prompt-words only, completion `None`). Schema-invalid non-stream responses likewise record no usage at all (`:185-198` order).

**[Minor] RL-12 `tests/test_phase3_governance_cache_guardrails.py:451-469` — B1 regression test asserts the mock commit call, not persistence.** Adequate as a line-regression guard (removing the commit fails it), but the demanded fresh-session SELECT proof still doesn't exist; the dev-PG harness from last pass (`test_security_and_health.py:240ff`) is the natural home for it.

**[Minor] `app/services/governance_service.py:14,64-67,103-106` — logger defined but never used; skip paths remain silent** (M7 remainder). Add `logger.warning` on the `db is None`/bad-id skips (without PII — ids are fine).

**[Minor] `app/services/authentication.py:49-51` — second key-hash SELECT per authenticated request** duplicates the repository lookup that already fetched the `APIKey` row. Return `(team, api_key_id)` from the repository instead of re-querying.

**[Minor] Audit growth — FN003 ×4** (`api/gateway.py:24`, `gateway_service.py:151,212,253`): endpoint/gateway signatures keep accreting positional params (`api_key_id`, `team`, `call_record`, …). Group governance/stream context into a small dataclass before Phase 4 adds more.

---

## 3. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status/log/diff` | HEAD `0fe83fa` (Phase 2 merged; Phase 3 uncommitted); 8 tracked files modified vs HEAD + untracked Phase 3 services/migration/tests |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **39 passed, 0 skipped**, 1 warning, exit 0, 1.33s (4 new tests: usage-commit, stream-redact/RPM, repair-success, cache-key-separation) |
| `python -m pytest -q` (system Python) | Not re-run this pass (venv authoritative; system env lacks pytest-asyncio — last measurement 11 passed/6 skipped, pre-Phase-3) |
| `.venv\Scripts\ruff.exe check app tests` / `ruff check .` | **All checks passed!** (both scopes; alembic excluded via `extend-exclude`) |
| `python -m mypy app` (system, 1.11.0, `[tool.mypy]`+pydantic) | **Success: no issues found in 35 source files** (no warnings) |
| `.venv\Scripts\python.exe -m mypy app` | Not run — mypy still not installed in venv (manifest now lists it; env not rebuilt) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **23 minor, 0 blocker/major** (40 files): EX005 ×3, FN003 ×4, CM-8 banner comments ×16 in the Phase 3 test file |
| CI (`.github/workflows/ci.yml`, unchanged this pass) | Exists (pytest-only, provisioned env, real-PG test excluded via `-k not …`, no fail-on-skip guard); result not executed here |
| `Get-Date` | Not run — shell permission denied; date-level timestamp (2026-12-23, +05:30) |

Mock mode only; 0 real provider calls by this review; `.env` never read.

---

## 4. Must-fix-before-Phase-4 vs can-defer

**Must fix (gate still FAIL — smallest first):**
1. **M2a:** don't synthesize-and-disguise repair content in real mode (mock-only synthesis, §2 snippet); add a real-mode repair test asserting 422-not-substitution.
2. **M3:** near-duplicate-entity guard or test-proven miss (`order 123` vs `124` must miss — e.g. exact-token mismatch short-circuit for short prompts, or threshold test demonstrating current behaviour + accepted-risk note in code).
3. **Carried evidence items (unchanged):** Alembic upgrade-from-empty smoke test; hash-storage read-back assert; CI fail-on-skip + install mypy in venv (manifest already fixed); breaker HTTP short-circuit/recovery + streaming error-path completion assertions.

**Can defer (minors — all remaining items in §1 grouped table):** stream fabricated-token accounting + schema-invalid usage gap, B1 test-strength (fresh-session SELECT), M4 INR estimate + concurrency overshoot documentation, M5 cache-ordering rationale, M7 warning logs, auth double-query, `call_record` ignore residue, Groq `Any`/stream-tool-calls/empty-choices, routing caveats (explicit bypass, static catalog, Team enum), 403→400s, `DATABASE_URL` SecretStr/singleton/`.env.example` DEBUG, lookup wire-or-drop, EX005/FN002/FN003 cleanups, banner comments, masked-prefix/HMAC, Float money, content-parts, shared httpx, `X-Request-ID` sanitisation, statement timeout, fake-clock breaker test, generic-500 test.

---

## 5. Appendix

**Files reviewed:** baseline `docs/reviews/code-review-2026-12-23-upto-phase3.md`; git status/log/diff vs `0fe83fa`; `app/services/{gateway_service,governance_service,guardrails_service,semantic_cache,authentication}.py` (full/current), `app/api/gateway.py`, `app/core/{config,exceptions}.py` (diff/grep), `app/db/session.py`, `app/models/team.py`, migration `a02e6a1ad9d6`; `tests/test_phase3_governance_cache_guardrails.py` (full, incl. 4 new tests) + 39-test inventory; `.github/workflows/ci.yml`, `pyproject.toml`, `requirements.txt`; provider/quota/resilience spot greps for regression. Phases 1–2 rows regression-checked via suite + greps, counts carried forward.

Deferred (not audited): Phase 4–6 — not specified / upcoming.

**Carryover one-liners:** migration-from-empty — still open; hash-storage read-back — still open; CI/fail-on-skip + venv mypy — partially closed (workflow exists, provisioned, pytest-only; mypy in manifest, absent in venv); breaker-HTTP/streaming-error tests — still open.

**Unverifiable in this run:** CI run results (workflow inspected only); real-PG persistence of usage rows via a fresh session (commit-call verified, SELECT-back not tested); stream `complete_attempt` against a real DB after body completion (mocked evidence only); cache collision rates in practice (no entity-near-duplicate test); exact clock time (Get-Date denied); committed state (Phase 3 uncommitted).

### Addendum — 2026-12-23 (+05:30, time unavailable)

Seventh-pass summary: both Phase 3 Blockers are genuinely fixed — usage now commits (B1, with a commit-asserting regression test) and streaming runs the shared governance pre-flight with redacted payload, RPM/budget checks and committed stream usage (B2, with stream PII/RPM + quota-success tests). M1 (per-key wiring via `request.state.api_key_id`), M6 (formats + tool-args) fixed in code; M4/M5 partially (token estimate + RPM-after-budget); M7 partially (explicit-None, still silent). The fix itself introduced one Major: mock-repair synthesis can disguise synthetic JSON as a real provider's response in real mode (M2a), with the subset validator (M2b) and cache entity-collision risk (M3) still open. No Phase 1–2 regressions; tooling green across pytest (39/0, venv), ruff (both scopes), mypy (system), audit.py (23 minors). Counts: Phase 3 Done 15 / Partial 6; cumulative Done 29 / Partial 27 / Missing 0 / Untested 3 of 59.

**Gate decision: ❌ FAIL — Phase 4 must not start until the real-mode repair-disguise (M2a), cache entity-collision guard+test (M3), and the four carried evidence items in §4 are closed; B1/B2 themselves are done.**
