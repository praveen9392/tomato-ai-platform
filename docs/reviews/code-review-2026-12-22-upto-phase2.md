# Code Review — Tomato AI Platform — Up to Phase 2

**Verdict (scope):** Auditing Phase(s) 1–2 (cumulative, from `upto phase2`); Phases 3–6 deferred, not audited. Spec: `tomato_ai_platform_phase_wise_plan.md` (Phase 1–2 tasks + acceptance checks, §1/§4 real-call policy, §6 rules), `Problem_statement.md`, and the `clean-production-python` skill (RL-1…RL-12) in `.agents/skills/clean-production-python/`. Plan `[x]` checkboxes were not trusted.

**Gate: ❌ FAIL — Phase 3 must not start.** Blockers B1–B5 below (unquota'd real calls possible in mock mode, default mock path broken, Groq is a stub, automatic real fallback, secret in URL/logs path). Counts cover Phases 1–2 only (38 rows = 13 P1 tasks + 6 P1 acceptance + 12 P2 tasks + 7 P2 acceptance; acceptance rows overlap tasks by design, per the plan):

| Phase | Done ✅ | Partial ⚠️ | Missing ❌ | Untested 🧪 | Denominator | Done % |
|---|---|---|---|---|---|---|
| Phase 1 | 1 | 10 | 3 | 5 | 19 | 5% |
| Phase 2 | 0 | 13 | 6 | 0 | 19 | 0% |
| **Total (S=1–2)** | **1** | **23** | **9** | **5** | **38** | **3%** (1/38) |

`Done` = implemented **and** tested with evidence. Code that exists but is untested/untestable in the repo is 🧪/⚠️, not ✅. 🔒/🧹 tags in tables point at Findings, where severities are assigned.

What the code does well (keep): no `print()`, no bare `except:`, no `TODO`/`NotImplementedError` in `backend/app` (grep-verified); parameterized SQLAlchemy queries throughout (only static `SELECT 1` in health); timezone-aware UTC datetimes everywhere; `secrets.token_urlsafe` for keys; `Literal["mock","real"]` + real-mode validator in settings; the isolated `SELECT … FOR UPDATE` reservation core in `quota_service.py:23-53` is the right shape — it is simply never called.

---

## Phase 1 — Foundation, DB, auth, gateway skeleton

| Item | Status | Evidence (file:line or test) | Gap / fix |
|---|---|---|---|
| T1 Backend skeleton, `.env.example`, Pydantic settings (`LLM_MODE=mock` default, invalid rejected) | ⚠️ Partial | `backend/app/core/config.py:19` Literal default `mock`; `:32-37` real-without-allow raises; `backend/.env.example:8-11` | No test for invalid mode or real-without-allow; `settings=get_settings()` at import `config.py:52`; secrets are plain `str` `:16,24-27` (not `SecretStr`); `DEBUG=True` default `:14`; `REAL_PROVIDER_CALL_LIMIT` unbounded `:21`; example sets `EVAL_ENDPOINTS_ENABLED=true` (`.env.example:19`). See M10. |
| T2 PostgreSQL async SQLAlchemy + Alembic initial migration | 🧪 Untested | `backend/app/db/session.py:11-23` async engine/sessionmaker; `backend/alembic/env.py:16` URL from settings; migrations `fbcf0f26255e` (teams/api_keys), `76704c0133ff` (usage/quota) | Migrations match models by inspection, but nothing runs them against PostgreSQL in tests (all DB access faked); no statement/pool timeouts `session.py:11-17`. Verify with a real-PG integration test / `alembic upgrade head` in CI. |
| T3 `GET /health/live` + `GET /health/ready` | ⚠️ Partial | `backend/app/api/health.py:13-19` live, `:22-35` ready (`SELECT 1`) | `test_health.py:14-17` tests live only; ready untested; DB call has no explicit timeout (`health.py:26`); ready failure not logged. |
| T4 Models `Team`, `APIKey`, `UsageRecord`, `RealProviderQuota`, `RealProviderCall` | 🧪 Untested | `models/team.py:11-32`, `models/api_key.py:11-35`, `models/usage_record.py:12-45`, `models/real_provider_quota.py:11-46` (all §1.3 ledger fields present on `RealProviderCall`) | Present and migration-synced by inspection; no schema/migration-sync test. `Team.routing_policy` free string `team.py:25`; money as `Float` `team.py:23`, `usage_record.py:39`. |
| T5 Cryptographically secure key generation | ✅ Done | `core/security.py:12-13` `secrets.token_urlsafe(24)` → `tomato_sk_…`; exercised via eval endpoint test `tests/test_gateway.py:158-160` asserting prefix | Adequate. (No direct unit test of length/uniqueness — minor.) |
| T6 Hash-only storage + masked prefix, raw shown once 🔒 | ⚠️ Partial | `core/security.py:5-7` SHA-256 hex; `:14` prefix = `raw_key[:16]`; `models/api_key.py:26-27` prefix + unique indexed hash; repo stores hash only `repositories/team_repository.py:47-52`; raw returned once `api/evaluation.py:41-42` | Plain SHA-256, no HMAC pepper/env secret (§1.5 “SHA-256/HMAC-SHA256 with a server-side secret”); prefix is first 16 chars (reveals 6 token chars), not masked `tmt_…a1b2` form; no test asserts stored value is hash-not-raw. |
| T7 Bearer auth resolving team | ⚠️ Partial | `services/authentication.py:35-45` parses `Bearer `, `:15-22` hash lookup; `repositories/team_repository.py:15-24` filters `is_active`; gateway depends on it `api/gateway.py:25`; request schema has no team field `schemas/chat.py:54-63` | Only missing-header path tested (`test_gateway.py:142-149`); every other gateway test overrides `get_current_team` (`:126-134`), bypassing real auth. Scheme check case-sensitive `authentication.py:40`. See M1. |
| T8 OpenAI-compatible request/response schemas | ⚠️ Partial | `schemas/chat.py:54-63` request, `:82-90` response, `:6-51` tool types; shape asserted in `test_gateway.py:170-175,237-247` | `content: str \| None` only (`:25`) rejects OpenAI content-parts arrays; empty `messages` allowed; no `n`/`stop` etc. Acceptable minimal subset must be a conscious, documented choice. |
| T9 `POST /v1/chat/completions` with mock response first 🔒 | ❌ Missing | Route `api/gateway.py:22-45`; but default wiring `providers/factory.py:9-12` registers only Gemini+Mistral, `services/routing_service.py:8-10` defaults to factory, `services/gateway_service.py:19-20` defaults to `RoutingService()` — `MockProvider` is never instantiated in app code (grep: tests only) | In mock mode the live app tries disabled-Gemini → Mistral (real call if key set, else 503). Tests pass only via `FakeProvider` overrides `test_gateway.py:118-124`. See B2/B1. |
| T10 Eval hooks `POST /api/eval/team`, `GET /api/eval/providers` (gated) | ⚠️ Partial | `api/evaluation.py:22-24` 404 when disabled, `:32-51` team, `:54-59` providers; tested `test_gateway.py:152-165` | Gate depends on import-time settings snapshot; `.env.example:19` ships `EVAL_ENDPOINTS_ENABLED=true`; fake-session test never asserts team/key persistence or stored hash. |
| T11 Eval provider names exactly match chaos names | ⚠️ Partial | `api/evaluation.py:58-59` returns registry names; `services/routing_service.py:48-57` parses `fail-provider=`; test asserts `["gemini","mistral"]` `test_gateway.py:164` | Internally consistent for registered names, but the plan's providers are Gemini+**Groq** — `groq` is absent from the factory, so `fail-provider=groq` silently no-ops. See B3. |
| T12 `model: "auto"` policy placeholder | ⚠️ Partial | `schemas/chat.py:57` default; `routing_service.py:31-36` policy fallthrough; auto tested with fakes `test_gateway.py:186-191` | Hardcoded name order, no policy↔provider data; production default path broken (T9). Detailed in P2-T6. |
| T13 Tests: health, hashing/auth, isolation, eval hooks, mock chat | ⚠️ Partial | 11 test functions total across 3 files (static count); live `test_health.py:14-17`, missing-key `test_gateway.py:142-149`, eval `test_gateway.py:152-165` | No hashing unit test, no valid/invalid/revoked/unknown key tests, no cross-team isolation test, no ready test, no real-DB test, no default-wiring mock test. See M1/M2. |
| A1 App starts and connects to PostgreSQL | 🧪 Untested | Engine creation `db/session.py:11-17` (lazy — import does not connect) | No evidence in this review (shell denied, `.env` not read, no integration test). Unverifiable here. |
| A2 Team created, receives one key via eval hook when enabled | ⚠️ Partial | `api/evaluation.py:32-42` → `services/team_service.py:18-30` → `team_repository.py:26-55` (flush+commit) | Fake-session test asserts only response prefix; team↔key linkage and hash-only storage unasserted. |
| A3 Valid keys work; invalid/revoked/unknown rejected | 🧪 Untested | Code: `team_repository.py:20` (`is_active` filter), `authentication.py:20-21` → 401 | Implemented by inspection; **zero** tests for valid, invalid, revoked, unknown keys. Only missing-header is tested. |
| A4 Bearer valid key → valid OpenAI mock response 🔒 | ❌ Missing | Fakes pass `test_gateway.py:170-175`; production default wiring returns 503/no-provider or calls real Mistral (T9) | Acceptance fails out-of-the-box in mock mode. See B1/B2. |
| A5 No provider API call in this phase 🔒 | ❌ Missing | Gemini/Groq gates exist (`providers/gemini.py:37-41`, `providers/groq.py:19-22`) but Mistral has **no mode gate** `providers/mistral.py:36-39` and is a default candidate | With `MISTRAL_API_KEY` set, mock mode makes real, unquota'd HTTP calls. See B1. |
| A6 Team identity from key, never client-supplied team id | 🧪 Untested | `authentication.py:40-45` + repo lookup; no team field in `ChatCompletionRequest` | Correct by inspection; no cross-team isolation test proves it. |

## Phase 2 — Providers, routing, streaming, tools, resilience

| Item | Status | Evidence (file:line or test) | Gap / fix |
|---|---|---|---|
| T1 Common interface: non-streaming, streaming, tools, normalized usage | ⚠️ Partial | `providers/base.py:7-28` `Protocol` (`chat_completion`, `stream_chat_completion`, `supported_models`); usage via `UsageInfo` `schemas/chat.py:66-71` | No dedicated tool-call contract (tools ride the same methods — acceptable if documented); Groq stub violates the contract (T3); streaming carries no usage. |
| T2 Deterministic `MockProvider` | ⚠️ Partial | `providers/mock.py:18-94`, failures `:27-35`, stream `:96-133`; tested `test_providers_resilience.py:15-54` | Content deterministic, envelope not (`uuid`/clock `:61,75-76`); `tool_choice` ignored (`:56`); streaming ignores tools entirely (`:96-109`); never wired into the app (T9/B2). |
| T3 Gemini + Groq adapters behind interface | ❌ Missing | Gemini real: `providers/gemini.py:24-209`; Groq stub: `providers/groq.py:26-48` raises `ProviderError` even when real+allow+key (`:33-35,:46-48`); factory omits Groq `providers/factory.py:9-12` | Groq = placeholder, missing. Gemini partial: reads `GEMINI_API_KEY` only (`gemini.py:33`) while plan/config name `GOOGLE_API_KEY` (`config.py:24`); key in URL (`:110`, B5); no adapter tests. See B3/M7. |
| T4 Real adapters inert unless `LLM_MODE=real` **and** `ALLOW_REAL_PROVIDER_CALLS=true` 🔒 | ⚠️ Partial | Gemini gate `gemini.py:37-41`; Groq gate `groq.py:19-22`; **Mistral: no gate** `mistral.py:36-39`; Groq-mock test only `test_providers_resilience.py:88-97` | One ungated real path defeats the rule. See B1. |
| T5 Routing `cheapest`/`fastest`/`best_quality`/explicit | ⚠️ Partial | Explicit match `routing_service.py:22-29`; hardcoded orders `:31-35`; explicit+cheapest tested `test_gateway.py:170-191` | Orders are name lists with no cost/latency/quality data anywhere in providers (grep: none); `fastest`/`best_quality` untested; unknown policy silently defaults `:36`. See M6. |
| T6 `model:"auto"` via authenticated team's policy | ⚠️ Partial | `gateway_service.py:38` passes `team.routing_policy`; `routing_service.py:16-45` | Policy is an unvalidated string (`team.py:25`, no enum/CHECK, eval-team creation can't set it); only `cheapest` exercised. |
| T7 Fallback on provider failure | ⚠️ Partial | `gateway_service.py:40-53` (non-stream), `:65-82` (stream) catch `ProviderError` → next candidate | Non-`ProviderError` failures (e.g. Gemini `json.loads` `gemini.py:64`, parse errors) escape the loop — no fallback. No gateway test with a raising provider. Real-mode fallback prohibited but implemented (B4). |
| T8 Retry/backoff + circuit breaker | ❌ Missing | Standalone `services/resilience.py:9-73`; unit test `test_providers_resilience.py:58-85`; grep: imported **only** by tests | Not wired into gateway/providers at all; `REAL_PROVIDER_RETRIES` (`config.py:22`) never read. Acceptance A3 fails integrated. See M3/M4. |
| T9 `X-Tomato-Chaos: fail-provider=<name>` | ⚠️ Partial | Header `api/gateway.py:26`; parse `routing_service.py:48-57`; skip+fallback `gateway_service.py:41-43,66-68`; test `test_gateway.py:193-200` | Skips the provider instead of forcing its failure — breaker/metrics never see a failure; `MockProvider.simulated_failure` unreachable via HTTP; unknown/`groq` names silently no-op. See M8. |
| T10 SSE streaming, OpenAI format | ⚠️ Partial | Mock chunks `mock.py:109-133`; Gemini/Mistral fake-stream `gemini.py:175-209`/`mistral.py:137-171`; route `api/gateway.py:33-39`; test `test_gateway.py:210-224` | Real adapters await the full completion then emit one chunk (not streaming); blocked-topic/no-provider errors raise inside the generator after 200 (`gateway_service.py:62,82`); mid-stream fallback concatenates two providers. See M5. |
| T11 Tool-call normalization | ⚠️ Partial | Schemas `schemas/chat.py:6-51`; Mock `mock.py:56-70`; Gemini parse `gemini.py:137-147`; Mistral passthrough `mistral.py:103-112`; tests `test_providers_resilience.py:27-35`, `test_gateway.py:226-247` | Mock emits only first tool with fixed `{"query":…}` args, ignores `tool_choice` and tool streaming; Gemini `json.loads(args)` unguarded `gemini.py:64`; no Gemini/Mistral adapter contract tests; Groq none. |
| T12 Request IDs + structured errors | ⚠️ Partial | Middleware `main.py:26-48` (contextvar, header, completion log); handler `main.py:51-67` `{error,detail,request_id}` for `AppBaseException` | No validation-error handler (FastAPI default echoes submitted `input` — prompts/PII), no generic-500 handler, `HTTPException` shapes inconsistent, error shape is not OpenAI `{error:{…}}`, client `X-Request-ID` trusted unbounded (`main.py:32`), completion `id` ≠ request id, zero tests assert any of it. See M5. |
| A1 Mock mode can test all routing policies | ❌ Missing | Default factory has no mocks (P1-T9); only `cheapest` tested with hand-made fakes | Policies `fastest`/`best_quality` untested anywhere. |
| A2 Simulate 429/5xx/timeout/connection | ⚠️ Partial | `mock.py:27-35`; direct unit test all four modes `test_providers_resilience.py:51-54` | Modes unreachable through gateway/chaos — only by poking `provider.simulated_failure` in-process. |
| A3 Circuit breaker opens (configured failures) / closes (recovery) | ❌ Missing | Isolated unit test passes by inspection `test_providers_resilience.py:58-72` | Breaker is never consulted by any request path, so the acceptance behavior does not exist in the system. |
| A4 Chaos forces mock failure → mock fallback | ⚠️ Partial | `test_gateway.py:193-200` (skip gemini-fake → mistral-fake) | “Mock fallback” is two fake real-named providers; default app has no mocks to fall back to. |
| A5 Streaming + tool-call tests pass with mocks | ⚠️ Partial | `test_gateway.py:210-266`; `test_providers_resilience.py:15-49` | Pass-by-inspection against fakes/direct units only; default wiring, real-adapter parsing, Mock tool-streaming untested. |
| A6 Gemini/Groq selectable only when explicitly enabled 🔒 | ❌ Missing | Gemini gate ok; Groq stub never succeeds; Mistral selectable in mock mode | A mock-mode request can select and call Mistral. No Gemini gating test. |
| A7 Global quota blocks a fourth real attempt 🔒 | ❌ Missing | Isolated reserve unit + mocked-DB test `test_providers_resilience.py:100-116`; `quota_service.py:11-55` | `reserve_real_provider_attempt` has **no caller** in app code (grep-verified); ledger never consulted before any send. See B1/M9. |

Cross-cutting hard-gate summary (Phases 1–2): quota ledger fields/model ✅ but enforcement ❌ (B1); secrets — hash-only keys ⚠️ (plain SHA-256, T6), provider keys plain `str` + Gemini URL key ❌ (B5); team isolation code ✅/tests ❌ (A6/M1); architecture — SDKs confined to `app/providers/` ✅, logic mostly in services ✅, but wiring bypasses services' own resilience/quota modules ❌.

---

## Findings by severity

### Blockers

**[Blocker] B1 — Real calls can be made with zero quota reservation; Mistral is not even mode-gated (plan §1.2–1.4, §4; Phase 2 real-mode rules; RL-2/RL-4).**
`services/quota_service.reserve_real_provider_attempt` is orphaned — no gateway/provider code calls it (grep: only `tests/test_providers_resilience.py:111`). `services/gateway_service.py:44-45` sends directly to providers. Gemini is mode-gated (`providers/gemini.py:37`) but still unlimited in real mode; **Mistral has no mode gate at all** (`providers/mistral.py:36-39`) and sits in the default candidate list (`providers/factory.py:9-12`, `routing_service.py:31-35`), so in default mock mode a configured `MISTRAL_API_KEY` produces real, uncounted calls — defeating the 3-attempt global cap and Phase 1's “0 real calls”. Fix (corrected shape — gateway must gain a DB session + request id, which it currently lacks):
```python
# providers/mistral.py — same gate as Gemini/Groq (or drop Mistral from the registry)
def _ensure_api_key(self) -> str:
    if settings.LLM_MODE != "real" or not settings.ALLOW_REAL_PROVIDER_CALLS:
        raise ProviderError("Mistral real provider is disabled in mock mode", status_code=503)
    ...

# services/gateway_service.py — reserve BEFORE send; complete the ledger after
if provider.name in REAL_PROVIDERS:  # gemini/groq (+mistral if kept)
    call = await reserve_real_provider_attempt(db, provider_name=provider.name,
                model_name=model_name, request_id=request_id)
    try:
        return await provider.chat_completion(request, model_override=model_name)
    except ProviderError as exc:
        await complete_attempt(db, call, outcome="http_error", http_status=exc.status_code)
        raise  # no retry, no real→real fallback in real mode
```

**[Blocker] B2 — Default mock mode cannot serve a request; `MockProvider` is dead code in production (plan §1.1, P1-A4, P2-A1).**
`providers/factory.py:9-12` registers only `gemini`+`mistral`; `MockProvider` (`providers/mock.py:18`) is instantiated only in tests. Every green gateway test injects `FakeProvider`s named `gemini`/`mistral` (`tests/test_gateway.py:118-124`) and overrides `get_gateway_service`/`get_current_team`, masking the broken default wiring. Fix:
```python
# providers/factory.py
@classmethod
def create_all(cls) -> list[LLMProvider]:
    if settings.LLM_MODE == "mock":
        return [MockProvider("gemini", "gemini-2.0-flash"), MockProvider("groq", "llama-3.1-8b-instant")]
    return [GeminiProvider(), GroqProvider()]  # Mistral only if gated + quota'd like the others
```
Add a no-override default-wiring test (real `GatewayService`/`RoutingService`, mock mode → 200).

**[Blocker] B3 — Groq adapter is a placeholder stub (plan P2-T3; RL-11 contract violation).**
`providers/groq.py:33-35` and `:46-48` always raise `ProviderError("…not invoked in automated tests")` even with `LLM_MODE=real`, allow=true, and a key present; the factory excludes it while routing orders reference `groq` (`routing_service.py:32-34`). The mandatory second provider cannot be smoke-tested. Implement it like Mistral's HTTP path (OpenAI-compatible `https://api.groq.com/openai/v1/chat/completions`, `Authorization: Bearer …` header, explicit `httpx` timeout from settings, parse `choices/tool_calls/usage` into the internal schemas), behind the same gate, with quota reserved by the gateway (B1).

**[Blocker] B4 — Automatic fallback to another real provider in real mode (plan §1.2/§4, P2 real-mode rule).**
`services/gateway_service.py:40-53` (and streaming `:65-82`) `continue`s to the next candidate on any `ProviderError` regardless of mode — i.e. a failed Gemini attempt silently spends a Groq/Mistral attempt. In real mode: do not fall through; surface the error (mock fallback only if the request explicitly permits it, never disguised as real). `if settings.LLM_MODE == "real": raise` after recording the attempt outcome.

**[Blocker] RL-2 `providers/gemini.py:110` — Gemini API key sent in the URL query string (`params={"key": api_key}`), and provider failures are `_raise … from exc` with `exc_info` logged at `gateway_service.py:47-51`** — httpx exception strings embed the request URL, so the key can land in logs/tracebacks (plan §1.4 “never print API keys in logs”). Send `headers={"x-goog-api-key": api_key}` instead (supported by the Gemini API) and keep keys out of exception text.

### Majors

**[Major] RL-12 — Auth/identity test matrix is absent.**
Only the missing-header case is tested (`tests/test_gateway.py:142-149`); valid, invalid, revoked (`is_active=False`), unknown keys, hash-vs-raw storage, and cross-team isolation (Team A key must never resolve Team B) have no tests, and the suite overrides `get_current_team` everywhere else (`:132`). Add repository-backed tests (fake session is fine if it honours the `where` clause — or a real PG test DB) asserting 401s and team resolution per key.

**[Major] RL-12 — `/health/ready`, DB-startup and migration acceptance are untested.**
`tests/test_health.py` covers `/` and `/live` only; `api/health.py:22-35` ready path, Alembic-vs-models sync, and “app connects to PostgreSQL” (P1-A1/A2) have no executable evidence. Add ready success/failure tests (broken session → 503) and one migration-upgrade integration test.

**[Major] P2-T8/A3 — Retry + circuit breaker exist only as unintegrated units.**
`services/resilience.py` is imported solely by tests; `gateway_service.py` never calls `retry_async`/`CircuitBreaker`. Wire per-provider breakers + bounded retry in the gateway (mock/transient only), or delete the module — unintegrated “resilience” is worse than none because it reads as done.

**[Major] RL-8/RL-9 (EX-14) `services/resilience.py:69-73` — `retry_async` retries *every* `Exception`** (validation/programming errors included), with no jitter, no total-time bound, and no real-mode zero-retry guard (`REAL_PROVIDER_RETRIES`, `config.py:22`, is never read — plan §1.3 requires retries=0 in real mode). Narrow to retryable `ProviderError`, add jitter + deadline, and force `max_retries=0` when `LLM_MODE=="real"`.

**[Major] RL-9 (EX-18/LG-10) `app/main.py:51-67` — error surface leaks and fragments.**
Only `AppBaseException` is handled; FastAPI `RequestValidationError` falls through to the default handler which echoes submitted `input` (prompts/PII) in the response; unhandled exceptions get Starlette's plain 500 with no `request_id`/boundary log; `HTTPException` sites return a different shape again; the custom shape exposes internal class names and is not OpenAI's `{error:{message,type,code}}`. Register handlers for validation (strip `input`) and generic `Exception` (generic message + request id, `logger.exception` once), and converge on one shape.

**[Major] P2-T10 — Streaming error/fallback semantics corrupt the stream.**
`gateway_service.py:62,82`: blocked-topic and no-provider errors raise *inside* the async generator, after `api/gateway.py:39` has already returned 200 `text/event-stream`; and `:69-80` falls through to the next provider after partial chunks were yielded, concatenating two completions. Pre-flightchecks (policy, candidate selection) before returning the `StreamingResponse`; once the first chunk is yielded, never switch providers — fail the stream.

**[Major] P2-T5/T6 — Routing policies are hardcoded name orders with no data.**
`routing_service.py:31-35` asserts gemini<groq<mistral cost etc. with no cost/latency/quality attributes on any provider; unknown policies silently default (`:36`); `Team.routing_policy` is an unvalidated string (`models/team.py:25`). Introduce a small provider catalog (cost/latency/quality per model, `Literal`/enum policies validated at team creation) and test all three policies plus explicit selection.

**[Major] RL-1/RL-9 (EX-3/EX-6) — Log-and-raise at every layer; no translation at boundaries.**
`services/authentication.py:23-32`, `services/team_service.py:31-40`, `api/gateway.py:46-54`, `api/evaluation.py:43-51` all catch, log, and re-raise, then `main.py:54-59` logs again (without traceback, so 5xx `AppError`s lose diagnostics); repository SQLAlchemy errors leak up untranslated into generic API-layer 500s. Log once at the boundary; let services propagate domain errors; translate `SQLAlchemyError` in the repository `from exc`.

**[Major] RL-4 `app/db/session.py:11-17`, `api/health.py:26` — DB calls have no explicit timeouts.**
Engine sets pool sizes but no `pool_timeout`/connect/statement timeout; readiness `SELECT 1` can hang on a dead pool. Set explicit pool/connect timeouts (and a statement timeout via `connect_args`/event listener) and bound the readiness probe.

**[Major] P2-T3 — Gemini adapter correctness gaps.**
Reads only `GEMINI_API_KEY` (`gemini.py:33`) while config/plan/example name `GOOGLE_API_KEY` (`config.py:24`, `.env.example:14`) — an operator following the plan gets “not configured”; `json.loads(tc.function.arguments …)` (`gemini.py:64`) raises raw `ValueError` on malformed client tool messages, escaping gateway fallback (which catches only `ProviderError`); `_parse_response(data: dict)` (`:125`, same `mistral.py:95`) is untyped and untested. Resolve `GEMINI_API_KEY or GOOGLE_API_KEY`, wrap decode errors as `ProviderError … from exc`, and add fake-`httpx` adapter tests (success, tool call, timeout, HTTP error).

**[Major] RL-10/RL-2 (CF-3/CF-5) `app/core/config.py:14-27,52` — unsafe config defaults and import-time singleton.**
Secrets/`DATABASE_URL` are plain `str` (printable in reprs/logs → use `SecretStr`); `DEBUG=True` default; `REAL_PROVIDER_CALL_LIMIT` unbounded (any value, incl. negative/huge, accepted — the “hard cap 3” is not enforced in config); `settings = get_settings()` at import (`:52`) freezes env for tests and couples import to a valid `.env`; `.env.example:19` enables eval endpoints. Bound the limit (`Field(3, ge=0, le=3)` or a deliberate-change escape hatch), default `DEBUG=False`, ship `EVAL_ENDPOINTS_ENABLED=false` in the example, and construct settings in the app factory/lifespan.

**[Major] P2-A7 quota-service standalone defects (even once wired).**
`quota_service.py:49` writes `outcome="reserved"` and nothing ever completes it (`success/http_error/timeout`, `http_status` stay empty — §1.3 ledger incomplete); cap comes from the pre-existing DB row (`:37-40`), not validated against settings, so a seeded `max_attempts=999` silently raises the global cap; first-use seeding races (two txs both insert `id=1` → one `IntegrityError`, unhandled); the test (`test_providers_resilience.py:100-116`) mocks the session and only exercises the exhausted branch. Add `complete_attempt`, clamp to settings, seed via insert-`on_conflict_do_nothing` + re-select `FOR UPDATE`, and test increment/commit against a real DB.

**[Major] P2-T9 — Chaos header does not force a failure.**
`gateway_service.py:41-43,66-68` *skips* the named provider, so no simulated failure is recorded (breaker/metrics blind), `MockProvider.simulated_failure` is unreachable over HTTP, and unknown names (incl. `groq`) silently do nothing (`routing_service.py:48-57`). Force the failure (set `simulated_failure="5xx"` on mocks / raise `ProviderError` through the normal failure path) and reject unknown provider names consistently with `/api/eval/providers`.

### Minors

- **[Minor] RL-11** `providers/gemini.py:125`, `providers/mistral.py:95`: bare `dict` parameters cross adapter boundaries — use `TypedDict`/Pydantic models for provider payloads. (No `Any` in app code — good.)
- **[Minor] RL-2/LG-9** `app/main.py:32`: client `X-Request-ID` accepted unbounded/unsanitised — apply a safe-id regex + length cap (skill `logging.md` request-context pattern); `core/logging.py:20-30` `JsonFormatter` drops all `extra=` fields, so structured fields would vanish.
- **[Minor] AS-6** `providers/gemini.py:109`, `providers/mistral.py:79`: new `httpx.AsyncClient` per request — share one client via lifespan/`app.state`.
- **[Minor]** `core/security.py:14`: masked prefix should be masked (`tomato_sk_…last4` style), not the first 16 chars of the secret; `models/api_key.py:26` `String(24)` then mismatches the plan's `tmt_…a1b2` example.
- **[Minor] PY-8** Money as `Float`: `models/team.py:23`, `models/usage_record.py:39` — integer minor units/`Decimal` (budget enforcement is Phase 3, but the column is created now).
- **[Minor]** `schemas/chat.py:25,58`: content-parts and empty-message validation gaps (see T8); unused `FunctionParameters` (`:31-36`) is dead code; `@router.post(..., response_model=ChatCompletionResponse)` (`api/gateway.py:22`) misdocuments the streaming branch.
- **[Minor]** `providers/mock.py:61,75`: random ids/clock make “deterministic” only content-deep; streaming ignores `tools`/`tool_choice` (`:56,96-109`).
- **[Minor]** `services/resilience.py:42`: half-open state admits unlimited requests (no single-probe guard) and the breaker’s shared mutable state has no lock (AS-8) — matters once wired.
- **[Minor] RL-7 (tests)** `tests/test_providers_resilience.py:68`: `time.sleep(0.1)` inside an async test blocks the loop and makes the recovery assertion timing-flaky; inject/patch the clock. Tests also clear `app.dependency_overrides` manually (order-coupled, TS-8) and share a module-level `TestClient` (`test_health.py:5`).
- **[Minor]** `services/authentication.py:40`: `Bearer ` scheme is case-sensitive (HTTP auth schemes are case-insensitive).
- **[Minor]** `models/lookup.py` + migration `974ce1b42630` are dead schema — nothing reads `lookup_types/values` (the breaker uses hardcoded strings, `resilience.py:17-19`). Wire it or drop it.
- **[Minor] Tooling** `backend/pyproject.toml:1-25`: ruff configured (E/F/I/UP/B/SIM), but **no mypy config at all** (TY-9) and no coverage gate; `requirements.txt:1-15` uses open `>=` ranges with no lockfile. Ruff select-list also omits BLE/TRY/T20/S/ASYNC groups that would have caught several findings above mechanically.

### Nits

- **[Nit]** `providers/groq.py:44`: `if False: yield ""` placeholder trick — disappears when B3 is implemented properly.
- **[Nit]** `models/usage_record.py:1`: blanket `# pylint: disable=duplicate-code` hides real duplication signal; remove or scope it.

---

## Tooling evidence

Shell was **denied** in this review session (both attempts returned `Permission denied: shell`), so no command below could be executed. Results are therefore *not run*, not assumed pass/fail:

| Command (intended, in `backend/`, mock mode) | Result |
|---|---|
| `ruff check .` | **Not run** — shell denied |
| `mypy` (if configured) | **Not run** — shell denied; and mypy is not configured (`backend/pyproject.toml` has no `[tool.mypy]`) — itself a finding (above) |
| `pytest -q` | **Not run** — shell denied. Static count: **11 test functions** (`test_health.py` 2, `test_gateway.py` 4, `test_providers_resilience.py` 5); execution pass/fail unknown |
| `python .agents/skills/clean-production-python/scripts/audit.py <in-scope paths>` | **Not run** — shell denied (script exists at that path) |

Static inspection substitutes used instead: grep-verified absence of `print(`, bare `except:`, `TODO`, `os.environ` reads, `time.sleep`/`requests` in `backend/app`; full read of every app/test/migration file listed in the Appendix; `pyproject.toml`/`requirements.txt`/`.env.example` review. No test in the repo can reach a real provider *as written in the test run* (adapters gated except Mistral — but tests never inject the real factory), and this review made **0 real provider calls** and never set `LLM_MODE=real`.

Tests missing per gap (minimum additions before Phase 3): auth valid/invalid/revoked/unknown + cross-team (M1); `/health/ready` success+failure and one real-PG migration test (M2); default-wiring mock-mode chat/stream/tool/chaos with **no dependency overrides** (B2/A4/A5); Gemini + Groq adapter tests via fake `httpx` (success/tool/timeout/HTTP-error, mode gating) (M7/B3); quota reserve→complete + cap against a real DB, concurrent reservations (B1/M9); `fastest`/`best_quality`/explicit-model routing (M6); settings validation (invalid `LLM_MODE`, real-without-allow, limit bounds) (M10); streaming blocked-topic-before-200 and no mid-stream provider switch (M5); request-id/error-shape assertions incl. validation-error non-echo (M5).

---

## Next actions (Phases 1–2 only)

**Must fix before Phase 3 (gate blockers, smallest/safest first):**
1. Gate Mistral exactly like Gemini/Groq (or remove it from the registry) and take it out of mock-mode candidates — one-line stop-leak (B1/B4, P1-A5, P2-A6).
2. Gemini key via `x-goog-api-key` header, not URL (B5); `SecretStr` + bounded `REAL_PROVIDER_CALL_LIMIT` + `DEBUG=False` + `EVAL_ENDPOINTS_ENABLED=false` in `.env.example` (M10).
3. Factory returns `MockProvider`s named `gemini`/`groq` in mock mode; add the no-override default-wiring test (B2, P1-A4, P2-A1).
4. Implement Groq's real HTTP adapter; resolve `GOOGLE_API_KEY` aliasing in Gemini (B3/M7).
5. Wire quota: reserve-before-send + `complete_attempt` outcomes in the gateway (needs session+request-id plumbing), no retries and no real→real fallback in real mode (B1/B4/M9, P2-A7).
6. Wire breaker/retry into the gateway for mock/transient failures only, real-mode retries forced to 0; make chaos force an actual provider failure (M3/M4/M8, P2-T8/A3).
7. Error handlers for validation (no input echo) and generic exceptions; pre-flight streaming checks before returning 200 (M5).
8. The missing-test list in Tooling evidence — especially auth matrix and default-wiring tests (M1/M2).

**Can defer (still Phases 1–2, non-blocking):** provider-catalog cost/latency data behind the three policies (M6 — hardcode is wrong, but a data-driven version can land with its tests in step 8's batch); shared `httpx.AsyncClient` (AS-6); masked-prefix format + HMAC pepper for team keys (T6); `Decimal` money columns; content-parts schema support; lookup-tables wire-or-drop decision; mypy strict config + expanded ruff groups in `pyproject.toml`.

---

## Appendix

**Files reviewed:** `tomato_ai_platform_phase_wise_plan.md`, `Problem_statement.md`, `AGENTS.md`, `.gitignore`; skill `SKILL.md` + `references/{exceptions,logging,production,design,testing,tooling}.md`; `backend/pyproject.toml`, `backend/requirements.txt`, `backend/.env.example`; all of `backend/app/` — `main.py`, `core/{config,security,exceptions,logging}.py`, `db/{base,session}.py`, `models/{team,api_key,usage_record,real_provider_quota,lookup,__init__}.py`, `schemas/{chat,evaluation}.py`, `api/{health,gateway,evaluation}.py`, `services/{authentication,team_service,gateway_service,routing_service,resilience,quota_service}.py`, `repositories/team_repository.py`, `providers/{base,mock,gemini,groq,mistral,factory}.py`; `backend/alembic/env.py` + versions `fbcf0f26255e`, `76704c0133ff`, `974ce1b42630`; `backend/tests/{test_health,test_gateway,test_providers_resilience}.py`; `frontend/README.md` (placeholder only — frontend is not a Phase 1–2 deliverable, noted for completeness, not counted).

Deferred (not audited): Phase 3–6 — not specified / upcoming.

**Not reviewed / unverifiable in this run:** live PostgreSQL connectivity and migration application (P1-A1) — shell denied and no integration test exists; contents/values of `backend/.env` (present on disk, gitignored per `.gitignore:8` — deliberately **not read**, so actual `LLM_MODE`/`EVAL_ENDPOINTS_ENABLED`/provider-key presence and any already-spent real-call count in the database are unknown); whether `.env` or secrets ever entered git history (needs shell/git access); test execution results (11 tests counted statically, none run); deployed-environment behaviour. Later-phase WIP note: blocked-topic checking exists in `gateway_service.py:22-28` ahead of Phase 3 — it does not break Phase 1–2 behaviour except via the streaming-timing issue in M5, which is filed under Phase 2 streaming. `UsageRecord` persistence (Phase 3) is absent but not counted against Phases 1–2.
