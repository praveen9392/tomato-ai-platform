> Last updated: 2026-12-23 (+05:30) — clock time unavailable (`Get-Date` shell permission-denied; date-level timestamp only)

# Focused Review — Exceptions, Logging, Comments & Clean Code (Phases 1–3 code)

**Scope:** `backend/app` + `backend/tests` on current disk (HEAD `0fe83fa`; Phase 3 uncommitted on top). Basis: `.agents/skills/clean-production-python/SKILL.md` + `references/{exceptions,logging,design,production,testing,tooling}.md` (read in full in this review series; SKILL.md re-read this pass). User's required architecture (no suppression; raise-with-context; translate once at boundaries; API/handlers own HTTP shaping; consistent shape; chaining `from exc`; retry only transient+bounded+real-0) checked against skill EX/LG/RL rules — they agree almost everywhere; refinements noted (skill: log *once at the boundary that handles it*, HTTP errors as RFC9457-ish consistent shape with stable `code` + `request_id`, 5xx logged with traceback, 4xx without).

## 1. Verdict summary

**Grade: sound skeleton, flawed seams.** There is **no suppression anywhere** — zero bare `except:`, zero `except: pass`, no `contextlib.suppress`, no catch-and-continue, no catch-and-return-default in `backend/app` (grep-verified). Provider translation (`httpx → ProviderError … from exc`, status mapping) and retry discipline (narrow `ProviderError`, jitter, cap, real-mode 0) are correct. The flaws are at the seams: three files log-and-re-raise at service/API layers (then the boundary logs again), the repository layer leaks SQLAlchemy errors untranslated, provider *parse* failures bypass the fallback loop entirely, and the central `AppBaseException` handler logs 5xx without a traceback. Comments are sparse and mostly good in `app/` (8 line comments total); the comment debt is concentrated in one test file (16 banners).

Counts:
- Catch sites in `backend/app`: **24 `except` clauses** across 11 files (inventory §2) — Suppress: **0**; Translate+raise: 10 (providers 9 + gemini JSON 1... see table); Handle (decision/logic + raise): 9; Log-and-raise duplication: **6 sites in 3 files**; silent no-op skips (non-except): 2 functions in `governance_service.py`.
- Log-and-raise (EX005 audit-flagged): **3** (`evaluation.py:46`, `authentication.py:32`, `team_service.py:38`) + 3 unflagged `AppBaseException` branches doing the same (`evaluation.py:43`, `authentication.py:25`, `team_service.py:31`) = **6 sites**.
- Banner/divider comments: **16**, all in `tests/test_phase3_governance_cache_guardrails.py` (CM-8); 0 in `backend/app` (8 line comments total there).
- Complex functions: **4** FN003-flagged (6–8 params) + `chat_completion`/`_invoke_provider` length hotspots (§6).
- Logger call sites in all of `app/`: **12**. Modules defining an unused logger: governance, gemini, mistral. Modules with no logger at all where failures occur: guardrails, semantic_cache, quota_service, resilience, routing (mostly fine — they raise and let the boundary log).
- `type: ignore`: 1 in app (`gateway_service.py:295`), 6 in tests. Blanket pylint disables: 2 (`usage_record.py:1`, `lookup.py:1`). TODO/FIXME/print/`os.environ`: **0** in `app/`.

**Focus-area gate: ❌ FAIL (narrow)** — no suppression/leak blockers, but the log-and-raise duplication, untranslated repository errors, parse-failure fallback bypass, and traceback-less 5xx boundary handler should be fixed before Phase 4 adds more error paths on top. All are small, mechanical fixes (§9).

---

## 2. Exception-handling findings

### Catch-site inventory (every `except` clause in `backend/app`)

| # | Site | Class | Notes |
|---|---|---|---|
| 1 | `api/health.py:32` `except Exception` → wait_for DB | **Translate+raise** | warn+exc_info once, `HTTPException(503) … from exc` ✓ boundary-correct (health is its own boundary). |
| 2 | `api/evaluation.py:43` `except AppBaseException` | **Log-and-raise (dup)** | info log then bare `raise` — pointless log noise (EX005 family). |
| 3 | `api/evaluation.py:46` `except Exception` | **Translate+log+raise** | error+exc_info, `HTTPException(500) … from exc` — chained ✓ but pre-empts the global handler, producing the FastAPI `{"detail":…}` shape instead of the app shape, and double-logs with the service layer below. |
| 4 | `services/authentication.py:25` `except AppBaseException` | **Log-and-raise (dup)** | warning+exc_info then bare `raise`; `main.py` handler logs again. Also catches its *own* `AuthenticationError` raised at `:23` inside the try (TRY301) — the log adds nothing. |
| 5 | `services/authentication.py:32` `except Exception` | **Log-and-raise (dup)** | error+exc_info then bare `raise` (EX-3 violation; audit EX005). |
| 6 | `services/team_service.py:31` `except AppBaseException` | **Log-and-raise (dup)** | as #4. |
| 7 | `services/team_service.py:38` `except Exception` | **Log-and-raise (dup)** | as #5 (EX005). |
| 8 | `repositories/team_repository.py:56` `except Exception` (create only) | **Handle (cleanup)** | rollback + bare `raise` ✓ correct cleanup, **no translation** — SQLAlchemyError leaks to service (EX-6), where it gets log-and-raised twice more. `get_active_team_by_key_hash` (`:15-24`) has no try at all — same leak, no rollback needed (read-only). |
| 9 | `services/resilience.py:77` `except ProviderError` | **Handle** | bounded retry (cap+backoff+jitter, real-mode 0 via settings `:72`), bare `raise` at cap ✓. **No log** on retry attempts (should warn per EX-14 examples — Minor). Non-ProviderError propagates immediately ✓ narrow. |
| 10 | `services/gateway_service.py:123` `except ProviderError` (`_invoke_provider`) | **Handle** | breaker + ledger complete + bare `raise` ✓ (log happens once at the loop catch #11). Non-`ProviderError`: no complete, no breaker record — propagates raw (see §3 chains). |
| 11 | `services/gateway_service.py:202` `except ProviderError` (fallback loop) | **Handle** | warning+exc_info per failed attempt ✓ appropriate (each attempt is a distinct event); real-mode re-raise ✓. Final failure then re-logged (without traceback) by `main.py` handler — duplication on the terminal path only. |
| 12 | `services/gateway_service.py:290` `except ProviderError` (stream) | **Handle** | breaker + ledger complete + bare `raise` ✓ (post-200 limitation in §4). |
| 13 | `providers/gemini.py:73` `except ValueError` (tool-args `json.loads`) | **Translate** | `ProviderError(400) … from exc` ✓ narrow, chained. |
| 14–16 | `providers/gemini.py:134,136,141` httpx Timeout/HTTPStatus/HTTPError | **Translate** | `ProviderError(504/status/502) … from exc` ✓ status preserved, generic messages (no key/PII) ✓. |
| 17–19 | `providers/groq.py:127,129,134` httpx ×3 | **Translate** | identical pattern ✓. |
| 20–22 | `providers/mistral.py:93,95,100` httpx ×3 | **Translate** | identical pattern ✓. (Gap: `resp.json()` `JSONDecodeError` and `_parse_response` errors are *outside* these translations — §3.) |
| 23 | `services/guardrails_service.py:51` `except json.JSONDecodeError` (tool args) | **Handle (degrade)** | falls back to regex-redacting the raw string — still redacts, never forwards raw args ✓ not suppression (failure path still redacts). |
| 24 | `services/guardrails_service.py:168` `except json.JSONDecodeError` (validate) | **Translate-to-value** | returns `(False, msg)`; caller raises `OutputValidationError` ✓ expected-failure-as-value is acceptable here (validation outcome is data, not an incident). |

**No `Suppress` class sites exist.** The only silent behaviours are *non-exception* skips: `governance_service.py:64-67,103-106` (`db is None` / non-UUID team → return, logger never called — grep `logger.` in file: none) and the stream-preflight chaos `continue` (`gateway_service.py:228-235`, breaker-recorded but unlogged). Both are fail-open-by-silence in governance's case (M7, carried) — budgets/usage silently off when miswired.

### Findings (severity order)

**[Major] EX-3/EX-6 `authentication.py:25-34`, `team_service.py:31-40`, `api/evaluation.py:43-51` — log-and-raise at every layer, repository errors untranslated.**
One DB failure on eval-team creation is logged at repository (nothing), team_service (error+exc_info), api/evaluation (error+exc_info, then converted to a *different-shaped* HTTPException so `main.py` never sees it) — two tracebacks for one incident, and the client shape depends on which layer caught it. On the auth path it's service-log → handler-log (below). Fix: delete the service/API try blocks entirely (let domain errors reach `main.py` handlers; translate SQLAlchemyError→domain error once in the repository):
```python
# team_repository.py — translate at the boundary (EX-6)
try:
    await self._db.commit()
except SQLAlchemyError as exc:
    await self._db.rollback()
    raise ExternalServiceError("team store unavailable") from exc  # or AppBaseException subclass
# authentication.py / team_service.py — no try/log at all; propagate to main.py handlers
```

**[Major] EX-17/LG-7 `main.py:53-69` — `AppBaseException` handler logs 5xx without a traceback, and every failure is logged twice on the provider path.**
`logger.warning("[GlobalHandler] …")` with no `exc_info` fires for 401s (right level, no traceback needed) *and* for 502/503/504 provider/quota errors (traceback needed). Provider failures already logged with `exc_info` at `gateway_service.py:204`, then re-logged here without one — duplication without information. Fix: branch on status — `logger.error(..., exc_info=exc)` only for ≥500, `logger.info/warning` without for 4xx — and drop the loop-side log for the terminal (real-mode re-raised) attempt, or drop the handler log for `ProviderError` specifically. Also stop leaking the class name (`"error": exc.__class__.__name__`, `:65`) — expose the stable `code` attribute instead (`exc.code` exists on every subclass).

**[Major] EX-6 `providers/{gemini,groq,mistral}.py` — parse failures bypass translation *and* fallback.**
`resp.json()` sits inside the httpx try but `JSONDecodeError` (a `ValueError`) matches none of the three `except` clauses; `_parse_response` runs *after* the try block (`gemini.py:144`, `groq.py:136`, `mistral.py:103`) and assumes dict-shaped payloads (`data.get`, `candidates[0].get`). A provider returning 200-with-garbage raises raw `JSONDecodeError`/`AttributeError`/`KeyError`, which `_invoke_provider` and the fallback loop (catching only `ProviderError`, `gateway_service.py:123,202`) do not handle → no fallback, generic 500 from `main.py`. Fix: widen the provider try to include parse, or wrap `_parse_response` calls:
```python
try:
    data = resp.json()
    return self._parse_response(data, model)
except (json.JSONDecodeError, KeyError, AttributeError, TypeError) as exc:
    raise ProviderError("Gemini returned malformed response", status_code=502) from exc
```
(httpx clauses unchanged, ordered before it.)

**[Minor] EX-14 `services/resilience.py:77-82` — retries are silent.** Bounded+jittered+real-0 ✓, narrow ✓, but no warning log before `asyncio.sleep` (skill example logs `call_retry` at WARNING). Add one `logger.warning("provider_retry", attempt=…, delay=…)` — resilience.py currently has no logger at all.

**[Minor] EX-18 shape inconsistency — `HTTPException` sites bypass the app shape.** Health 503 (`health.py:34-37`), eval-disabled 404 and eval API-layer 500 (`evaluation.py:24,48-51`) render FastAPI's default `{"detail": …}` with no `request_id`, while handler-rendered errors use `{error, detail, request_id}`. Register an `HTTPException` handler in `main.py` that re-shapes to the app format (preserving `detail` when it's a string).

**[Minor] LG-7 (supplementary ruff TRY400 ×3)** — `logger.error(..., exc_info=exc)` at `evaluation.py:47`, `authentication.py:33`, `team_service.py:39` should be `logger.exception(...)` for the skill's literal rule — functionally identical output; fix opportunistically when deleting the log-and-raise blocks above (they mostly disappear).

**[Minor] `main.py:92-94` generic handler `logger.exception` outside an `except` block (ruff LOG004).** Starlette invokes handlers from within its except context, so `sys.exc_info()` should populate — but this is unverified (no generic-500 test exists, carried gap) and fragile across Starlette versions. Make it explicit: `logger.error("unhandled_exception", exc_info=(_exc.__class__, _exc, _exc.__traceback__))` and add the missing handler test.

---

## 3. Failure-path chains

Notation: `raise → catch@site (action) → … → response`. **Bold** = break/duplication/leak.

**Bad API key.** `authentication.py:44/47` raise `AuthenticationError` (outside any try in `get_current_team`) → `main.py` AppBase handler (warn, no traceback — correct for 401) → `401 {error:"AuthenticationError",detail,request_id}` ✓ clean. *DB-down variant:* repo `execute` raises `SQLAlchemyError` (untranslated, #8) → `authentication.py:32` logs error+exc_info, bare-raises → **main generic handler logs `logger.exception` again** → generic 500 ✓ no leak, **double traceback log**.

**DB down (chat path).** `check_team_budgets` SELECT raises → no catch in governance/gateway → main generic handler (single `logger.exception`) → generic 500 ✓ **cleanest chain in the app** (fail-closed: no provider call).

**Provider 429/5xx/timeout.** Adapter: httpx → `ProviderError(status) from exc` ✓ → `_invoke_provider` breaker+complete+bare raise → loop logs warning+exc_info (`gateway_service.py:204`) → mock: next candidate (**fallback ×2 preserved**); real: re-raise → **main handler warns again without traceback** → `{error:"ProviderError",detail:"…returned HTTP 429",request_id}` ✓ no leak (messages carry status only; chained httpx cause is never rendered to clients, and with header-based keys the URL in any logged traceback is key-free).

**Invalid JSON / malformed provider body.** `resp.json()` `JSONDecodeError` or `_parse_response` KeyError/AttributeError → **not** `ProviderError` → **escapes `_invoke_provider` and the fallback loop entirely** → main generic 500 (single log, no leak) but **no fallback attempted** — a single malformed 200 kills the request even in mock-fallback policy. Break identified in §2 Major.

**Validation 422.** Pydantic raises before handler code → validation handler strips `input` ✓ → `{error:"ValidationError",detail:[{loc,msg,type}],request_id}`. No dedicated log (middleware completion INFO at 422 covers it — acceptable). **Break (minor):** `detail` is a list here, a string everywhere else.

**Budget/RPM 429.** Raised in `_preflight_governance` (governance functions raise directly, no log) → main AppBase handler (warn, no traceback — correct for 4xx) → consistent shape ✓ single log ✓.

**Quota exhausted.** `reserve_real_provider_attempt` raises `ProviderError(429)` *before* the send-try (`gateway_service.py:107-112`) → loop catches, logs warning+exc_info, real-mode re-raises → main handler warns again. **Double log** (same terminal-path duplication as provider failures). Stream preflight path: reserve raises before any response exists → single main-handler log ✓.

**Blocked topic.** `check_blocked_topics`/`_check_blocked_topics` raise `PolicyViolationError(403)` pre-provider (both paths) → main handler warn → `{error:"PolicyViolationError",detail:"Request blocked by team policy: '<topic>'",request_id}` — topic string is team *configuration*, not user PII ✓ no leak. Never logged with exc_info (correct for 4xx) ✓.

**Cache/embedding failure.** No catches in `semantic_cache.py` — any exception (e.g. pathological embedding input) propagates from `lookup`/`store` → main generic 500: **fail-closed for a non-critical dependency** (a cache hiccup should degrade to a miss with a warning, not a 500). Low probability with current pure-Python hashing, but the seam is wrong-shaped (Minor).

**Streaming mid-flight error.** `ProviderError` after chunks yielded: breaker+ledger recorded, bare raise (`gateway_service.py:290-299`) → Starlette aborts the body; **no handler can shape the response** (headers sent) — client sees truncation, server log gets the traceback from uvicorn/starlette. No leak, no corruption, no fake error frame. Accepted SSE limitation; ensure nothing downstream assumes a terminal error frame.

---

## 4. Global handler audit (`app/main.py`)

| Handler | Verdict |
|---|---|
| `AppBaseException` (`:53-69`) | Shape/status/request_id ✓. **Gaps:** no `exc_info` for 5xx (Major above); logs *every* AppBase error at WARNING including expected 401/403/429s (LG: 4xx at INFO/WARNING without traceback is fine — level is acceptable, traceback absence is the 5xx problem); leaks internal class name in `error` field (`:65`) instead of stable `code`; detail is developer message (all current messages are safe/generic ✓ — verified call sites carry no prompts/PII/keys). |
| `RequestValidationError` (`:72-88`) | Strips `input` ✓ (the PII/prompt-echo hole from pass 1 stays closed; test still green). Gaps: no dedicated log line (middleware completion INFO at 422 mitigates); `detail` list-vs-string inconsistency; handler params `_request`-unused is fine (ruff ARG would flag — not enabled). |
| `Exception` (`:91-102`) | Generic 500 + `logger.exception` once + request_id ✓ shape-consistent. Gaps: LOG004 fragility (see §2 Minor — make `exc_info` explicit); **no test exercises this handler** (generic-500 test carried over multiple passes); ordering correct (specific handlers registered before catch-all; Starlette MRO matching verified by passing 401/422/429 shape tests). |
| `HTTPException` (implicit FastAPI default) | **Gap:** default `{"detail":…}` shape, no `request_id` — affects health-503, eval-404/500. Register a reshaping handler (Minor §2). |
| Middleware (`:27-50`) | Sets `request.state.request_id` + contextvar ✓ (fixed pass 2). Residual: client `X-Request-ID` trusted raw/unbounded (`:33` — length/log-bloat only; HTTP layer strips CRLF); contextvar reset in `finally` runs when `call_next` returns the *StreamingResponse*, before the body finishes streaming — any late generator logs lose the id (currently no logs in stream generators, so latent only). Completion log fires only on handled paths — handled exceptions return through `call_next` normally ✓. |
| Streaming errors | Handlers cannot shape post-200 failures (§3) — inherent; current behaviour (abort + server log, ledger/breaker recorded) is correct-shaped. |

---

## 5. Comments audit

Inventory (grep-driven, `backend/app` + `backend/tests`): **16 banner comments**, all in `tests/test_phase3_governance_cache_guardrails.py` (`# ---…---` pairs at lines 110/112, 151/153, 186/188, 222/224, 295/297, 354/356, 393/395, 441/443 — CM-8). Zero banners in `backend/app` (the `### commands auto generated` markers in `alembic/versions/*` are Alembic-generated, excluded from count). Eight line comments exist in all of `app/`:

- `core/config.py:18` `# Provider execution mode and real-call safety gates` — section label (CM-9 borderline; harmless, could prefix the *why*).
- `services/governance_service.py:16` `# Deterministic INR per 1K tokens by provider/model for cost estimation` — explains the table's purpose ✓ acceptable (what+why).
- `services/guardrails_service.py:102` `# In Python, bool is a subclass of int; reject bool for integer/number.` — model *why* comment ✓ (CM-1 exemplar).
- `guardrails_service.py:191` `# One controlled repair attempt using MockProvider ONLY (never real provider calls)` — why/constraint ✓ (caps emphasis is borderline CM-10 shouting-adjacent; substance is good).
- `guardrails_service.py:209-210` — why-comment for the mock-only synthesis guard ✓.
- `models/usage_record.py:1`, `models/lookup.py:1` — `# pylint: disable=duplicate-code` blanket disables (Minor: scope them or drop pylint config duplication; the two models are structurally similar but not identical — disable hides future drift).

No commented-out code, no ALL-CAPS shouts, no `# end if` markers found. Docstrings: every public service/provider/gateway function carries one (spot-verified across services/providers/gateway); missing-module-docstring is disabled in pylint config (`pyproject.toml:22` prior pass) — modules rely on class/function docstrings, acceptable. Stale/misleading docs found: `test_record_usage_persists_simulated_record` name claims persistence but asserts mock flush/commit calls only (carried Minor); `test_llm_mode_is_mock` fine. `# type: ignore` sites: 1 in app (`gateway_service.py:295`, correct code `[arg-type]`, no reason text), 6 in tests (fake-repo/type mismatches, codes present). Zero TODO/FIXME in `app/` or `tests/`.

Fix per class: delete the 16 banners (replace with nothing — test names carry the structure); scope or remove the 2 pylint disables; keep the guardrails why-comments as the model.

---

## 6. Complexity / clean-code findings

Function hotspots (lines counted from current files; params incl. `self`):

| Function | Size / params | Assessment + decomposition |
|---|---|---|
| `gateway_service.py:151` `chat_completion` | ~60 lines, 6 params (+`self`) | Fallback loop + validate + record + store inline. Extract `_execute_candidates(...)` (loop) and `_finalize_response(...)` (validate→record→store); introduce a `GovernanceContext(team, api_key_id, db, request_id)` dataclass used by all three gateway entry points (also kills FN003 ×3 below). |
| `gateway_service.py:212` `prepare_stream` | ~40 lines, 6 params | Candidate/reserve loop → `_select_stream_candidate(candidates, chaos_target)`. |
| `gateway_service.py:253` `stream_chat_completion` | ~47 lines, **8 params** | Worst FN003. Same context dataclass + `_record_stream_usage(...)` extraction (also fixes fabricated-token locality). |
| `gateway_service.py:78` `_invoke_provider` | ~55 lines, keyword-only tail ✓ | Acceptable; the keyword-only design is the model the other three should copy via the context object. |
| `api/gateway.py:24` endpoint | 6 params | Idiomatic FastAPI `Depends/Header` — FN003 acceptable here by framework convention; leave. |
| `guardrails_service.py:178` `validate_or_repair_response` | ~45 lines | Extract `_attempt_mock_repair(response_format, error) -> str \| None` (the synthesis branch `:208-216` especially). |
| `semantic_cache.py:99` `lookup` | ~38 lines | Fine; `_prune_expired` + signature already extracted. |
| Providers `chat_completion`/`_parse_response`/fake-stream (`gemini.py`, `groq.py`, `mistral.py`) | ~30–50 lines each ×3 | **Triplicated shape**: httpx post with timeout → translate → parse → fake-stream-by-full-completion. Extract shared helpers (`_post_json`, OpenAI-shaped `_parse_openai_response`, `_stream_from_completion`) into `providers/base.py` — third repetition reached (skill SD-2). |

Duplication inventory:
- Blocked-topic logic ×2: `guardrails_service.py:56-67` (live, both paths via preflight) and **dead** `gateway_service.py:58-68` `_check_blocked_topics` (zero callers — grep-verified; prepare_stream migrated to preflight). Delete the dead copy.
- Token-estimate word-count ×2: `gateway_service.py:144` (preflight) and `:275-277` (stream usage) — extract `_estimate_prompt_tokens(request)` in governance.
- Auth double SELECT: `repositories/team_repository.py:15-24` fetches `APIKey`+team; `authentication.py:49-51` re-queries `APIKey.id` by hash. Return both from the repository.
- Provider parse/stream triplication (above).

Dead code: `_check_blocked_topics` (above), `FunctionParameters` (`schemas/chat.py:31`, zero usages), lookup models (carried), unused `logger` objects in governance/gemini/mistral, `TypeVar T` redundancy is gone (PEP 695 in use, mypy-clean). Mutable shared state: breaker dict + cache entries + rate-limiter buckets live on the app-scoped `GatewayService` — all mutated from async code without locks; single-loop asyncio makes check-then-append atomic in practice (no awaits inside `check_and_record`/`allow_request` critical sections — `record_failure` etc. are sync) ✓ acceptable, documented risk if ever threaded. Naming: no grab-bag modules (`utils`/`helpers` absent ✓); `data` params in provider parsers (NM-6, carried minor); `svc` in `api/gateway.py:16` (minor).

---

## 7. Logging-on-exceptions audit

12 logger call sites exist in `app/`; configuration happens once (`main.py:17`, entry point ✓ LG-2, though at import time — carried minor). Duplication map:

| Failure | Logs emitted | Verdict |
|---|---|---|
| Bad API key (401) | main handler WARNING (no traceback) ×1 | ✓ once, right level for 4xx |
| DB down at auth | auth service ERROR+exc_info → main generic `logger.exception` | ✗ **twice, both with traceback** |
| DB down at budget/store | main generic only (`database is unavailable` path is health-only) | ✓ once |
| Provider failure (mock, fallback succeeds) | gateway loop WARNING+exc_info per failed attempt | ✓ once per attempt (correct — distinct events) |
| Provider failure (real, terminal) | gateway loop WARNING+exc_info → main handler WARNING (no traceback) | ✗ twice, second adds nothing |
| Quota exhausted (non-stream) | loop WARNING+exc_info → main WARNING | ✗ twice (same as above) |
| Quota exhausted (stream preflight) | main handler only | ✓ once |
| Budget/RPM 429 | main handler WARNING only | ✓ once, correct level |
| Blocked topic 403 | main handler WARNING only | ✓ once |
| Validation 422 | middleware completion INFO only | ~ acceptable (no dedicated line) |
| Provider parse error → 500 | main generic `logger.exception` | ✓ once (but wrong outcome — §3) |
| Eval-team DB error | team_service ERROR+exc_info → evaluation ERROR+exc_info → HTTPException (main handler bypassed) | ✗ twice + shape break |

No PII/secrets/prompts in any log message found (messages carry provider names, status codes, team/topic config strings, counts — verified at all 12 sites + `main.py:40-46` completion log uses `request.url.path` only ✓). `JsonFormatter` still drops `extra=` fields (`core/logging.py:20-30`, carried minor — all current call sites use %-args, so nothing is lost today). Retry attempts unlogged (§2 Minor). Governance skip paths unlogged (§2). Unused loggers: governance, gemini, mistral (§6).

---

## 8. Tooling evidence (exact)

| Command | Result |
|---|---|
| `git status/log/diff --stat HEAD` | HEAD `0fe83fa`; Phase 3 uncommitted (8 tracked modified + untracked Phase 3 services/migration/tests/docs) |
| `.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **42 passed, 0 skipped**, 1 warning, exit 0, 1.54s |
| `.venv\Scripts\ruff.exe check app tests` / `ruff check .` | **All checks passed!** (project config: E,F,I,UP,B,SIM — no BLE/TRY/T20/LOG/G/S/ASYNC enabled) |
| Supplementary (read-only evidence, NOT project config): `.venv\Scripts\ruff.exe check --extend-select BLE,TRY,T20,LOG,G app tests` | **57 findings**, exit 1 — dominated by TRY003 (long messages outside exception class, ~45; the skill's tooling baseline explicitly ignores TRY003, so treat as noise) + TRY300 ×5, TRY400 ×3, TRY301 ×1, LOG004 ×1, no BLE findings in the visible tail |
| Supplementary narrow: `ruff check --extend-select BLE,TRY400,TRY301,LOG004 app` | **5 findings**: TRY400 ×3 (`evaluation.py:47`, `authentication.py:33`, `team_service.py:39`), TRY301 ×1 (`authentication.py:23`), LOG004 ×1 (`main.py:94`) |
| `python -m mypy app` (system, 1.11.0, `[tool.mypy]`+pydantic plugin) | **Success: no issues found in 35 source files** |
| `.venv\Scripts\python.exe -m mypy app` | Not run — mypy not installed in venv (in `requirements.txt`, env not rebuilt) |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | **23 minor, 0 blocker/major** (40 files): EX005 ×3, FN003 ×4, CM-8 banners ×16 (all in `test_phase3…py`) |
| `Get-Date` | Not run — shell permission denied; date-level timestamp (2026-12-23, +05:30) |

Mock mode only; 0 real provider calls; `.env` never read.

---

## 9. Prioritised fix list (smallest first, mapped to rules)

**Must fix (exception architecture):**
1. **Delete log-and-raise blocks** in `authentication.py:25-34`, `team_service.py:31-40`, `api/evaluation.py:39-51` (EX-3/LG-8) — services propagate, `main.py` logs once; simultaneously fixes the eval-endpoint shape break. ~15 lines removed.
2. **`main.py` AppBase handler:** branch logging on status (≥500 → `logger.error(..., exc_info=exc)`, 4xx → warning/info without) and emit `exc.code` instead of class name (EX-17/LG-7, EX-10); add the missing generic-500 + AppBase-5xx handler tests (RL-12) and make the generic handler's `exc_info` explicit (LOG004).
3. **Translate at boundaries** (EX-6): repository `SQLAlchemyError → domain error … from exc` (both methods); provider parse wrap (JSON decode + `_parse_response` inside the translation try) so malformed 200s become `ProviderError(502)` and participate in fallback.
4. **Register an `HTTPException` handler** re-shaping to `{error, detail, request_id}` (EX-18 consistency), covering health-503/eval-404/500.
5. **Log governance skips + retries:** `logger.warning` on db-None/bad-id returns and in `retry_async` before sleep (EX-14, LG-13); delete unused loggers (governance/gemini/mistral) or use them.

**Deferrable polish:** delete dead `_check_blocked_topics` + `FunctionParameters`; delete 16 test banners; `GovernanceContext`/`StreamContext` dataclasses (FN003 ×4); provider parse/stream helper extraction (SD-2); auth single-query return; token-estimate helper extraction; scope/remove 2 pylint disables; `logger.exception` TRY400 touch-ups; `X-Request-ID` sanitisation; enable `BLE,TRY` (minus TRY003), `T20`, `LOG/G` in project ruff select so these classes stay caught by CI.

---

## 10. Appendix

**Files reviewed:** `SKILL.md` (+ references read in full this series); git status/log/diff; every `except` and `logger.` site in `backend/app` (grep inventories quoted above); `app/main.py`, `app/api/{gateway,evaluation,health}.py`, `app/services/{authentication,team_service,gateway_service,governance_service,guardrails_service,semantic_cache,resilience,quota_service,routing_service}.py`, `app/repositories/team_repository.py`, `app/providers/{gemini,groq,mistral,mock,base,factory}.py` (translation blocks + spot reads), `app/core/{config,exceptions,logging}.py`, `app/schemas/chat.py`, `app/models/usage_record.py`/`lookup.py` (pylint lines); `backend/tests/test_phase3_governance_cache_guardrails.py` (banners, error-path tests) + suite-wide grep for tests/comments; `pyproject.toml` (ruff/mypy config), `requirements.txt`. Phases 4–6 features out of scope except where existing code touches exceptions/comments (blocked-topic path audited as Phase 3 behaviour).

Deferred (not audited): Phase 4–6 — not specified / upcoming.

**Grep patterns used:** `except|suppress|raise`, `logger\.(info|warning|error|exception|debug|critical)`, `print\(|TODO|FIXME|except:|time\.sleep|os\.environ`, banner regex `#\s*-{3,}|#\s*={3,}|#{3,}`, `^\s*#\s` (app comments), `type: ignore|pylint: disable|TODO|FIXME|XXX|HACK`, `logger = logging.getLogger`, `_check_blocked_topics|FunctionParameters`.

**Unverifiable in this run:** whether Starlette's generic-handler invocation preserves `sys.exc_info()` for `logger.exception` (no generic-500 test exists — flagged, not asserted); CI execution results (workflow inspected only); black/pylint hook results (not invoked); exact clock time (Get-Date denied); committed state (Phases 2–3 work still uncommitted on top of `0fe83fa`).

### Addendum — 2026-12-23 (+05:30, time unavailable)

Focused-review summary: the exception architecture is structurally sound — **zero suppression sites** (no bare/silent excepts anywhere in `backend/app`), provider translation and retry discipline correct, handlers shape-consistent for the main paths, no PII/secrets in any log message. The defects are seam duplication (6 log-and-raise sites across auth/team/evaluation, then re-logged at the boundary; AppBase handler drops tracebacks for 5xx), one broken chain (provider parse failures escape translation *and* fallback), and comment/complexity debt concentrated in one test file (16 banners) and the accreting gateway signatures (FN003 ×4). Tooling: venv pytest 42 passed, ruff green (project select), supplementary BLE/TRY/LOG run 57 findings dominated by baseline-ignored TRY003 with 5 meaningful (TRY400 ×3, TRY301, LOG004), mypy green (system), audit.py 23 minors. Fix list in §9 is mechanical and small.

**Gate decision (this focus area): ❌ FAIL (narrow) — fix the §9 must-fix items (de-log service layers, boundary exc_info, translate repository/parse errors, HTTPException reshaping) before Phase 4 adds more error paths; no suppression or leak blockers exist.**
