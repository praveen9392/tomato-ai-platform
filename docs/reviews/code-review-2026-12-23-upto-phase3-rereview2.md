> Last updated: 2026-12-23 (+05:30) — clock time unavailable (`Get-Date` shell permission-denied; date-level timestamp only)

# Re-Review 2 — Tomato AI Platform — Up to Phase 3 (eighth pass, Phase 3 fix verification)

**Scope:** Cumulative Phases 1–3; Phase 3 fix verification, Phases 1–2 regression-checked on touched paths; Phases 4–6 deferred. Baseline: `docs/reviews/code-review-2026-12-23-upto-phase3-rereview.md` (B1/B2 fixed last pass; M2a/M3 + carried evidence items were the gate). Git: HEAD still `0fe83fa`; Phase 3 still uncommitted (8 tracked modified incl. `authentication.py`, docs; untracked Phase 3 services/migration/tests). Mock mode only; **0 real provider calls by this review** (tests monkeypatch `LLM_MODE` in-process — inspected only); `.env` never read.

**Gate: ❌ FAIL — Phase 4 must not start yet (narrow).** B1/B2 hold (no regressions), M2a (real-mode repair disguise) and M3's numeric-entity collision are genuinely fixed in code and tested. The gate fails on: validator depth still subset-only with type-blind synthesis (M2b — nested-invalid responses pass silently, so A6 is not fully met), and the four carried evidence items, all still open (migration-from-empty, hash-storage read-back, CI fail-on-skip/venv-mypy, breaker-HTTP/streaming-error behavioural tests). No Blockers remain in code.

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 (carry-forward) | 5 | 11 | 0 | 3 | 19 | 26% |
| Phase 2 (carry-forward) | 9 | 10 | 0 | 0 | 19 | 47% |
| Phase 3 (rereview → now) | 15 → **17** | 6 → **4** | 0 | 0 | 21 | 81% |
| **Total** | **31** | **25** | **0** | **3** | **59** | **53%** |

Tooling: venv pytest **41 passed, 0 skipped** (2 new tests); ruff green both scopes; mypy green (system, warning-free); audit.py 23 minors.

---

## 1. Disposition table

| ID | Finding | Status now | Fresh evidence (file:line / test) | Remaining gap |
|---|---|---|---|---|
| M2a | Real-mode repair synthesis disguises synthetic JSON as provider response | **Fixed** | Synthesis now gated `settings.LLM_MODE == "mock"` (`guardrails_service.py:147-149`, comment states the no-disguise rule); real mode falls through to `OutputValidationError` 422 (`:157-160`) with the original response untouched. New `test_json_repair_real_mode_raises_422_instead_of_synthesizing` (`test_phase3…:544-564`, monkeypatched real mode, passed in venv). Repair still makes no real call in either mode (builtin `MockProvider` only, `:130-144`); mock success (`:501-515`) and invalid-twice-exactly-one-attempt (`:412-437`) still pass | None for the disguise itself. Synthesis remains subset-bound (M2b). |
| M2b | Validator subset; synthesis type-blind | **Still open (Major)** | Validator unchanged: top-level `type` + `required` presence only (`guardrails_service.py:102-113`); synthesis fills every required field with the string `"repaired"` regardless of declared type (`:153`) — and the subset validator then accepts it even for integer/array-typed fields | Nested properties/types/enums/patterns are never checked — invalid nested output passes silently (no repair triggered), so A6 holds only for flat object schemas. Fix: use the `jsonschema` library (add to requirements) or document+test the subset and make synthesis type-aware. |
| M3 | Cache entity collisions; tools/params blindness; unbounded growth | **Partially fixed** | Numeric-entity guard added: exact `numeric_tokens` tuple must match (`semantic_cache.py:14,68,115,123,153`); `test_cache_near_duplicate_entity_misses` (order 123 vs 124, `:567-588`, passed). Params signature (temperature/tools/tool_choice/response_format) intact (`:53-60,116`); hit-after-validation ordering intact (store after validate) | Non-numeric entity collisions (names, SKUs without digits) still rely on cosine≥0.85 only. Entries still unbounded (`:147` append, TTL-prune only `:93-97`) — no cap/eviction. Lexical hashing rather than semantic embeddings (carried). |
| M4 | Budget in-flight estimate (token ✓ last pass; INR ✗) | **Partially fixed** | Token side unchanged and working (projected check `governance_service.py:77-81`, estimate at `gateway_service.py:144-145`). INR side unchanged: used-only check (`governance_service.py:83-87`) — an INR-crossing request is still admitted, only the next is rejected | Add INR estimate (`estimate_cost_inr(provider, estimated_tokens)` — provider unknown at preflight, use selected/default rate or a conservative max-rate). Concurrency overshoot (no lock/reservation across parallel requests) still undocumented in code. |
| M5 | Ordering: RPM-before-budget; cache-vs-governance; hit usage | **Fixed\*** | RPM after budget (`gateway_service.py:145-148`, unchanged from last pass ✓). Ordering now documented: `docs/architecture/data-flow.md:13-15` states preflight sequence (blocked → redact → budgets → RPM), cache check for non-streaming after preflight, stream usage commit at completion | \*Cache hits still consume RPM + require budget headroom and write no usage row — now at least documented-by-position in data-flow.md, but the *rationale* (hits charged) is implicit. Acceptable if intended; one-line doc note would close it fully. |
| M7 | Governance silent fail-open (isinstance guards) | **Partially fixed** | Guards are explicit-`None` (`governance_service.py:64,103`) as last pass | Still **silent**: `logger` (`:14`) is never called anywhere in the file (grep `logger.` — none); non-UUID `team_id` still returns silently (`:66-67,105-106`). Miswiring remains invisible except by absent rows. |
| B1 | Usage commit (regression re-check) | ✅ Still fixed | `await db.commit()` in `record_usage` (`governance_service.py:124`); commit-asserting regression test passes (`:451-469`). Ordering vs quota unchanged and sound (quota commits inside `_invoke_provider` precede the usage commit) | Test-strength caveat carried (mock session asserting the call, no fresh-session SELECT). Schema-invalid responses still record no usage (raise before `record_usage`, `gateway_service.py:185-198`). |
| B2 | Streaming parity (regression re-check) | ✅ Still fixed | Shared `_preflight_governance` both paths (`gateway_service.py:134-149,161,222`); sanitized copy streamed (`api/gateway.py:36-54`); stream-end `record_usage` committed (`:279-289`); stream quota reserve/complete intact (`:225-273`) | Stream `completion_tokens` still fabricated from chunk count (`:278`) — persisted estimates feed budget sums as if measured (Minor). Stream error-path completion exists in code (`:290-298`), untested. Streams skip cache/schema (documented position in data-flow.md:14-15). |
| M1 | Per-key RPM + usage-by-key (regression re-check) | ✅ Still fixed | `request.state.api_key_id` flow intact (`authentication.py:49-51`, `api/gateway.py:34,42,52,63`, `gateway_service.py:146-148,191,282`) | Two-keys-same-team endpoint test still absent (Minor). Auth double-SELECT carried (Minor). |
| M6 | PII formats + tool args (regression re-check) | ✅ Still fixed | Regexes unchanged (`guardrails_service.py:10-16`, 5-5 phone + case-insensitive PAN); recursive tool-args redaction (`:28-51`). Stream PII test still passes | Tool-args redaction still has no dedicated test (Minor). |
| B3/B4/B5, M4-retry, M5-errors, M6-stream, M9, M11, M13, M7-core (P1/P2 regression) | Previously Fixed | ✅ No regressions | Full 41-test venv suite green incl. quota (stream+non-stream), mock factory, Groq/Gemini gates, chaos, routing policies, health-ready, settings validation, validation-no-echo, auth valid/invalid+revoked(repo test from last pass), default-wiring stream/chaos, breaker persistence | — |

### Carried Phase-2 evidence items (one line each)

| Item | Status now |
|---|---|
| Migration-from-empty smoke test | **Still open** — no Alembic upgrade test exists (grep tests: none); the real-PG repository test needs a pre-migrated dev DB and is excluded in CI (`ci.yml:37`). |
| Hash-storage read-back assert | **Still open** — only in-memory `hash != raw` asserted (`test_security_and_health.py:249-250` in the PG test); no SELECT of stored `key_hash`/`key_prefix`. |
| CI fail-on-skip + venv mypy | **Still open (partially closed)** — workflow exists, provisioned, pytest-only, PG test excluded, no fail-on-skip guard (`ci.yml:36-37` unchanged); `mypy` added to `requirements.txt` but still **not installed in the venv** (`No module named mypy` this run). |
| Breaker HTTP short-circuit/recovery + streaming-error tests | **Still open** — breaker test still white-box `state=="open"` (`test_security_and_health.py:157-158`); no HTTP-level short-circuit/recovery or stream-error completion test added. |

### Minors disposition (grouped; changed items in detail in §2)

Still open, unchanged: banner comments CM-8 ×16 (audit.py lists `test_phase3…:110-443`); cache metrics global/under-`/v1` (`api/gateway.py:67-74`); mock cost rates at real prices (`governance_service.py:17-22`); Groq `Any`/stream `tool_calls`/non-stream empty-choices (`groq.py:66-94,136,148-170`); chaos/policy 403 (`gateway_service.py:75`, `routing_service.py:53`); `DATABASE_URL: str` + singleton + `.env.example DEBUG=true` (`config.py:16,54`); dead lookup schema; EX005 ×3; masked prefix/plain SHA-256; Float money; content-parts; per-request httpx clients; unsanitised `X-Request-ID`; no statement timeout; real-sleep breaker unit test; generic-500 test. Mostly fixed: `call_record` typing (param now `RealProviderCall \| None`, `gateway_service.py:259`; one stale `# type: ignore` remains `:295`). New minor: FN003 ×4 after preflight extraction (audit.py).

---

## 2. Regression / new findings

No Blockers. No Phase 1–2 regressions. One Major remains (M2b, carried in substance — the fix for M2a is correct and complete; the *validator depth* was never addressed):

**[Major] M2b `app/services/guardrails_service.py:102-113,153` — validator accepts nested-invalid output, and synthesis ignores declared field types.** Only top-level `type` (object/array) and `required` presence are checked; a response like `{"status": 123}` for `{"required":["status"],"properties":{"status":{"type":"string"}}}` passes, nested required/enum violations pass, and the mock-mode synthesis fills `"repaired"` strings for fields declared integer/array/object (accepted by the same shallow check at `:154-156`). So A6 ("invalid structured output triggers repair") is false for nested-invalid output. Fix: add `jsonschema` to requirements and validate with `Draft202012Validator` (synthesis from `properties` types: string→`"repaired"`, integer→`0`, boolean→`true`, array→`[]`, object→recurse), or explicitly document + test the subset as a known limitation.

**[Minor] `app/services/gateway_service.py:275-288` — stream usage tokens fabricated from chunk count** (carried): persisted via committed `record_usage`, labelled simulated in mock mode, but in real mode estimates feed budget sums as if measured. Capture adapter-reported usage or mark stream records estimated.

**[Minor] `app/services/governance_service.py:14,64-67,103-106` — silent governance skips persist** (M7 remainder): add warning logs (ids only, no PII) on the `db is None`/bad-UUID paths.

**[Minor] `app/services/authentication.py:49-51` — second per-request `SELECT APIKey.id` by hash** duplicates the repository lookup; return `(team, api_key_id)` from `TeamRepository` instead.

**[Minor] Audit FN003 growth** (`gateway_service.py:151,212,253` — 6–8 params after preflight/stream context accretion): group governance/stream context into a small dataclass before Phase 4 adds more.

---

## 3. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status/log/diff` | HEAD `0fe83fa` (unchanged); Phase 3 uncommitted (8 tracked modified incl. docs, untracked Phase 3 services/migration/tests) |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **41 passed, 0 skipped**, 1 warning, exit 0, 1.51s (2 new: real-mode repair 422, cache entity miss) |
| `python -m pytest -q` (system Python) | Not re-run (venv authoritative; system lacks pytest-asyncio) |
| `.venv\Scripts\ruff.exe check app tests` / `ruff check .` | **All checks passed!** (both scopes) |
| `python -m mypy app` (system, 1.11.0, `[tool.mypy]`+pydantic) | **Success: no issues found in 35 source files** (warning-free) |
| `.venv\Scripts\python.exe -m mypy app` | Not run — `No module named mypy` in venv (manifest fixed last pass, env not rebuilt) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **23 minor, 0 blocker/major** (40 files): EX005 ×3, FN003 ×4, CM-8 banner comments ×16 |
| `Get-Date` | Not run — shell permission denied; date-level timestamp (2026-12-23, +05:30) |

Mock mode only; 0 real provider calls by this review; `.env` never read. CI (`.github/workflows/ci.yml`, unchanged) inspected only.

---

## 4. Must-fix-before-Phase-4 vs can-defer

**Must fix (gate still FAIL — smallest first):**
1. **M2b:** real JSON-Schema validation (nested) + type-aware synthesis, or explicitly document/test the subset; keep the M2a mock-only synthesis guard.
2. **Carried evidence items:** Alembic upgrade-from-empty smoke test; hash-storage read-back assert; CI fail-on-skip guard + install venv mypy (manifest done); breaker HTTP short-circuit/recovery + streaming error-path completion tests.

**Can defer (all remaining minors):** M4 INR estimate + concurrency-overshoot documentation, M5 cache-hit rationale one-liner, M7 warning logs, stream fabricated-token accounting + schema-invalid usage gap, B1 fresh-session SELECT test, M1 two-keys endpoint test, auth double-SELECT, `call_record` ignore residue, Groq `Any`/stream-`tool_calls`/empty-choices, routing caveats (explicit bypass, static catalog, Team enum), 403→400s, `DATABASE_URL` SecretStr/singleton/`.env.example` DEBUG, lookup wire-or-drop, EX005/FN003 cleanups, banner comments, masked-prefix/HMAC, Float money, content-parts, shared httpx, `X-Request-ID` sanitisation, statement timeout, fake-clock breaker test, generic-500 test.

---

## 5. Appendix

**Files reviewed:** baseline `docs/reviews/code-review-2026-12-23-upto-phase3-rereview.md`; git status/log/diff vs `0fe83fa`; `app/services/{guardrails,governance,semantic_cache,gateway,authentication}.py` (current), `app/api/gateway.py`, `app/core/config.py` (grep), `docs/architecture/data-flow.md`, `.github/workflows/ci.yml`, `pyproject.toml`/`requirements.txt` (diffs), `tests/test_phase3_governance_cache_guardrails.py` (new tests + inventory), `tests/test_security_and_health.py` (breaker/repo tests); provider/quota spot greps. Phases 1–2 rows regression-checked via suite + greps.

Deferred (not audited): Phase 4–6 — not specified / upcoming.

**Carryover one-liners:** migration-from-empty — still open; hash-storage read-back — still open; CI/fail-on-skip + venv mypy — partially closed (workflow exists/provisioned, no skip guard; mypy in manifest, absent in venv); breaker-HTTP/streaming-error tests — still open. Ruff alembic exclusion — closed (prior pass).

**Unverifiable in this run:** CI execution results (inspected only); real-PG persistence via fresh-session SELECT (commit-call verified, read-back not tested); stream `complete_attempt` against a real DB after body completion (mocked evidence only); cache collision behaviour for non-numeric entities (no test/data); exact clock time (Get-Date denied); committed state (Phase 3 uncommitted).

### Addendum — 2026-12-23 (+05:30, time unavailable)

Eighth-pass summary: M2a is fixed exactly as specified (mock-only synthesis guard `guardrails_service.py:147`, real-mode 422 test passing, no real-call path in repair) and M3's numeric-entity collision is fixed with an exact-numeric-tuple guard plus a passing 123-vs-124 miss test. B1/B2/M1/M6 hold with no regressions; M4 gained only the token estimate (INR still used-only, concurrency overshoot undocumented), M5's ordering is now documented in `data-flow.md` (RPM after budget; cache after preflight), M7 remains silent. The one remaining Major is validator depth (M2b): still top-level subset, synthesis type-blind. Tooling all green in the venv (41 passed/0 skipped, ruff both scopes, mypy system, audit 23 minors); venv mypy and the four carried evidence items remain open. Counts: Phase 3 Done 17 / Partial 4; cumulative Done 31 / Partial 25 / Missing 0 / Untested 3 of 59.

**Gate decision: ❌ FAIL — Phase 4 must not start until validator depth/synthesis typing (M2b) and the four carried evidence items in §4 are closed; M2a/M3/B1/B2 themselves are done.**
