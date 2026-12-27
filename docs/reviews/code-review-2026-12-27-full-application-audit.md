# Tomato AI Platform — Full-Application Audit (Backend + Frontend + Config/CI/Deployment)

> Last updated: 2026-12-27 (+05:30, date-level — `Get-Date` was shell-permission-denied in this session)
> Audit type: fresh whole-application audit (security, clean code, features, missing things). Not a phase re-review.
> Baseline: prior reports in `docs/reviews/` (2026-12-22…24) were used only as a checklist to re-verify against current code — every claim below was re-checked in the current tree.
> One correction to prior reports, re-verified: `backend/alembic/versions/56bf736c9b39_add_phase4_tables.py` creates **7 tables** (`create_table` at lines 23, 36, 55, 69, 88, 113, 128) and there is no duplicate `token_budget`. The stale "duplicate token_budget" blocker text from an earlier pass does not describe the current file.

---

## 1. Executive summary

**Verdict: NOT READY to demo as-is, NOT READY to deploy. Backend core (Phases 1–4) is substantially built and its test suite passes in mock mode, but the redesigned frontend + new user-auth layer introduced demo-blocking breaks, and one cross-team data-theft bug and two quota/secret-design flaws must be fixed before any demo or deployment.**

Severity counts in this report: **4 Blocker, 14 Major, 13 Minor, 1 Nit group (4 items)**.

### Top 5 risks (plain language)

1. **A team can steal another team's demo orders in one click.** The refund "seed demo orders" button reassigns `ORD-100/ORD-101` to whichever team clicks it last (`backend/app/api/refund_agent.py:100-102`). The other team's data silently vanished and becomes readable by the thief. [B1]
2. **The login system signs tokens with the database password as the key.** If `JWT_SECRET` is unset (it is not defined anywhere), tokens are HMAC-signed with `DATABASE_URL` (`backend/app/core/security.py:50-52`). Anyone who learns the DB connection string can forge any user's session token. [B2]
3. **The refund agent can burn the project's 3 lifetime real-provider calls.** It calls the LLM gateway with no mock-only lock; in real mode every refund resolution reserves and spends quota (`backend/app/services/refund_agent_service.py:49-55`). The plan explicitly forbids agents/evals from spending quota. The eval runner correctly refuses real mode; the agent does not. [B3]
4. **Both "get a sandbox key" buttons in the UI are broken.** They call a non-existent path with wrong field names, and the dev proxy couldn't reach the real path anyway (`frontend/src/App.tsx:166`, `frontend/vite.config.ts:8-11`). A first-time demo user with no key is stuck. [B4]
5. **Returning users who lose their browser storage can never get their API key back.** Login returns no key (by design — keys are hash-only), and there is no key-rotation endpoint at all. The UI then offers only the broken sandbox button. [M-S7 / §6]

### Demo / deploy readiness

- **Demo:** fix B1, B3, B4 and the login-key-recovery path first (all small). The seeded-demo flow (signup → gateway → observability → prompts → refund) is otherwise clickable.
- **Deploy (Phase 5):** not ready. No Docker/compose/deployment artefacts exist, migrations-from-empty have never been executed by any test or CI job, CI would go red on the new auth code's lint errors, and `frontend/dist` + `frontend/node_modules` are tracked in git (see §5–§7).

### What is genuinely good (verified, not assumed)

- Quota ledger: reserve-before-send inside `SELECT … FOR UPDATE`, commit before the provider call, chaos checked before reserving, retries 0 and no real-provider fallback in real mode — on both the non-streaming and streaming paths (`backend/app/services/quota_service.py:37-63`, `gateway_service.py:92-112, 228-249`). Cap is clamped to ≤3 (`config.py:21`).
- Team identity is always derived from the API key, never from a client-supplied team id (`backend/app/services/authentication.py:37-52`); repository auth is active-key-only (`team_repository.py:17-26`). No string-built SQL anywhere in `backend/app` (grep clean; the only `text()` is static `SELECT 1` at `api/health.py:27`).
- Secrets hygiene in source: no real keys/passwords found in `backend/app`, `frontend/src`, or `frontend/dist` (grep; only obviously fake test strings, e.g. `tests/test_phase4.py:181`). `.env` is gitignored (`.gitignore:8-10`); `.env.example` uses placeholders.
- No `print()`, bare `except:`, `eval/exec`, `shell=True`, `pickle`, `yaml.load`, scattered `os.environ`, naive datetimes, `time.sleep`, or mutable defaults in `backend/app` (grep clean). Provider calls all carry explicit httpx timeouts. Frontend has no `dangerouslySetInnerHTML`, no `console.*` leftovers, and typed API responses (`frontend/src/types.ts`, strict tsconfig).

---

## 2. Feature-completeness matrix (plan Phases 1–4 + §7 checklist, backend vs frontend)

Plan source: `docs/tomato_ai_platform_phase_wise_plan.md` (phases at lines 248–615, §4 policy at 619–677, §7 checklist at 782–814).

| Area (plan ref) | Backend | Frontend | Overall |
|---|---|---|---|
| Foundation/settings/health (P1.1–1.3) | ✅ Done — `core/config.py:19-39` (invalid `LLM_MODE` rejected by `Literal`, real mode requires allow-flag), `api/health.py:14-37` | ⚠️ Health badge polls `/health/ready` (`App.tsx:143-153`) | **Done** |
| Team/API-key auth, hash-only (P1.4–1.7, §1.5) | ⚠️ Partial — secure generation + hash-only storage (`core/security.py:19-22`, `models/api_key.py:27`), team-from-key (`authentication.py:48`); but plain SHA-256, no pepper (M-S1) | ⚠️ Partial — key in `localStorage`, show/hide (`App.tsx:40,533-543`) | **Partial** |
| User signup/login/JWT (new, unplanned layer) | ⚠️ Partial — `api/auth.py` + `models/user.py` + migration `a5ced5b55722` exist; JWT secret fallback (B2), no tests (M-T2) | ⚠️ UI gate at `App.tsx:395`; JWT never sent to any resource route | **Partial** |
| OpenAI chat contract (P1.8–1.9) | ✅ Done — `schemas/chat.py:54-91`, `api/gateway.py:27-107` | ✅ Playground sends completions (`App.tsx:186-206`) | **Done** |
| `model: "auto"` via team policy (P1.12, P2.6) | ✅ Done — `routing_service.py:52-66` (invalid policy rejected only on the auto path) | ⚠️ Options are `auto/mock-fast/mock-strong` (`App.tsx:623-627`); `mock-fast` is not a supported model of any factory provider, so it silently falls back to policy routing — the label lies about what ran | **Partial (UI labels)** |
| Eval hooks `/api/eval/team` + `/providers` (P1.10–1.11) | ✅ Done when enabled — `api/evaluation.py:31-48`; names come from the same registry the chaos header validates against (`gateway_service.py:70-76`) | ❌ Broken — calls `/v1/eval/teams` (B4) | **Partial** |
| Provider interface + Mock/Gemini/Groq (P2.1–2.4) | ✅ Done — `providers/base.py`, `mock.py`, `gemini.py`, `groq.py`; real adapters inert unless both gates on (`gemini.py:47-55`, `groq.py:42-50`). Mistral adapter exists but is dead code (m-C3) | — | **Done** (parse-wrap gap M-C1) |
| Routing policies cheapest/fastest/best_quality + explicit (P2.5) | ✅ Done — `routing_service.py:17-66` | ⚠️ No policy/chaos controls in UI | **Partial (UI missing)** |
| Fallback / retry / circuit breaker (P2.7–2.8) | ✅ Done (mock) — `resilience.py:13-82`, fallback loop `gateway_service.py:174-210`, real-mode re-raise `:205-206` | — | **Done** |
| Chaos header (P2.9) | ✅ Done — parse `routing_service.py:69-78`, force-fail before quota `gateway_service.py:92-97, 228-235` | ❌ No chaos UI (grep: only marketing copy at `App.tsx:599`) | **Backend done, UI missing** |
| SSE streaming (P2.10) | ✅ Done — `gateway.py:39-60`, `gateway_service.py:212-299`; real adapters buffer-then-emit (self-documented `docs/releases/known-issues.md:3`) | ❌ No streaming UI (grep clean for `stream` in `frontend/src` except copy) | **Backend done, UI missing** |
| Tool calls (P2.11) | ⚠️ Partial — normalization in schemas/adapters; mock emits only the first tool with fixed args (`mock.py:63-77`) | ❌ No tools UI | **Partial** |
| Request IDs / structured errors (P2.12) | ✅ Done — `main.py:54-142` (central handler, sanitised validation errors) | ✅ Banner/toasts surface errors | **Done** (shape quirk m-S2) |
| Budgets/RPM/usage (P3.1–3.6) | ⚠️ Partial — token projection + RPM 429s (`governance_service.py:38-87`); INR budget never projected, concurrent overshoot possible (M-S8). Cache hits record no usage (`gateway_service.py:164-167`) | — | **Partial** |
| Semantic cache, team-scoped, TTL/threshold (P3.7–3.8) | ✅ Done — team-keyed dict, model+params+numeric-token guards (`semantic_cache.py:99-157`); metrics endpoint is global, not per-team (`api/gateway.py:110-117` ignores the team) | ⚠️ No cache-metrics screen | **Partial** |
| PII redaction before provider (P3.9–3.10) | ⚠️ Partial — guardrail redaction on the request path is real (`guardrails_service.py:39-53`, applied `gateway_service.py:143`); trace preview uses a weaker second redactor on the *original* text (M-S5) | ✅ Traces labelled "Redacted" (`App.tsx:735`) | **Partial** |
| Blocked topics (P3.11) | ✅ Done — `guardrails_service.py:56-67` (403) | — | **Done** |
| JSON-schema validation + one mock repair (P3.12–3.13) | ⚠️ Partial — validator + one repair exist (`guardrails_service.py:178-223`); mock-mode synthesis at `:208-216` fabricates schema-valid content (mock-mode only, commented as deliberate) | — | **Partial** |
| Prompt registry (P4-A) | ⚠️ Partial — version/promote complete (`prompt_service.py:11-94`), but actor (`created_by`/`promoted_by`) is client-supplied (`api/prompts.py:49,89`, `schemas/prompt.py:13,17`) and **no gateway render path exists** (chat schema has no prompt reference, `schemas/chat.py:54-64`) | ⚠️ Create/list/promote UI exists (`App.tsx:785-851`) with a stale-selection bug (M-C4) | **Partial** |
| Eval runner (P4-B) | ✅ Done — refuses real mode (`eval_runner_service.py:106-109`), compares versions/models, stores reports (`:154-168`) | ⚠️ Hardcoded dataset per run, latest-run-only display (`App.tsx:306-326, 888`); no dataset builder, no run history | **Partial (UI)** |
| Async observability (P4-C) | ⚠️ Partial — queue/worker/lifespan wiring real (`observability_service.py:57-166`, `main.py:29-35`); but trace provider/cost/cache/fallback/retry fields are fabricated defaults (M-C2) and streams emit no trace | ⚠️ Cards + provider bars exist (`App.tsx:675-729`); spend shown as raw JSON block (`:722-727`) | **Partial** |
| Refund agent (P4-D) | ⚠️ Partial — tools deterministic and team-scoped (`refund_tools.py:10-129`), LLM via gateway (`refund_agent_service.py:49-55`); seed theft (B1), real-spend vector (B3), `gateway_provider` always `"mock"` (`:68`) | ⚠️ Seed/lookup/resolve UI exists (`App.tsx:897-950`) — seed button is the B1 trigger | **Partial** |
| Real-call quota ledger cap 3 (P1/P2, §1.2–1.4) | ✅ Done — see Executive summary positives. Dashboard remaining uses DB max only, diverging from enforcement's `min(db, settings)` (`observability_service.py:203-206` vs `quota_service.py:43`) — Minor | ✅ Quota progress bar (`App.tsx:692-699`) | **Done** |
| Phase 5 integration/deployment | ❌ Missing — no Dockerfile/compose anywhere (glob clean), no deploy config; `docs/deployment/deployment-process.md` is 5 lines; migrations-from-empty never executed (M-T2) | ⚠️ UI runs via Vite dev server + proxy only | **Missing** |
| Phase 6 perf/docs/demo | ⚠️ Partial — load script exists (`backend/scripts/load_test_streaming.py`, no `__main__`, no recorded results); ❌ no root `README.md` (repo root listing; `frontend/README.md:1-3` still says "upcoming"), no screenshots/demo/walkthrough found | — | **Mostly missing** |

### §7 mandatory checklist (28 items, plan lines 784–814), current status

Done (backend-verified): OpenAI chat completions · Bearer auth + team isolation · SSE (backend) · tool calls (backend, partial mock) · Gemini+Groq adapters · mock default · `auto` policy (backend) · chaos (backend) · three routing policies · timeout/429/5xx/retry/breaker · per-key RPM 429 · provider usage accounting · team-scoped semantic cache · blocked topics · quota ledger cap 3 · mock-only tests/demo paths (backend).
Partial: API-key hashing (no pepper) · budgets (INR projection) · PII in traces · JSON-schema repair · prompt registry (no render path, spoofable actor) · eval comparison (UI) · async traces (fabricated fields, no stream traces) · dashboard metrics (hollow inputs) · refund agent (B1/B3).
Missing: `/api/eval/team` from the UI · live deployment · README + 20-minute walkthrough ready (plan line 814).

---

## 3. Security findings (severity-ordered) + verified positive controls

### Blockers

**[B1] Critical — Refund seed endpoint steals another team's orders.**
`backend/app/api/refund_agent.py:96-102`: seed loads `MockOrder` by its global primary key (`models/refund.py:16`, `order_id` alone) and, if the existing row belongs to a different team, **reassigns `existing.team_id = team.id`** and reports it as seeded.
*Scenario:* Team B (any valid API key) calls `POST /v1/agents/refund/orders/seed`. Team A's `ORD-100` (customer name, items, amounts) now belongs to B; A gets 404s; B reads A's orders via `GET /orders/{id}` (`refund_agent.py:107-124`, correctly team-scoped — against the stolen row).
*Why it matters:* direct cross-team data theft + availability loss; violates plan §6.11 (team isolation explicit everywhere) and the Phase-3/4 acceptance "Team A cannot read Team B's data".
*Fix:* make the PK composite `(team_id, order_id)` (new migration), and in seed: skip rows that exist under *any* team (seed only absent ones for the caller):

```python
existing = await db.get(MockOrder, (team.id, order.order_id))
if existing is None:
    db.add(order); seeded.append(order.order_id)
# never touch another team's row
```

Add a two-team seed test (seed as A, seed as B, assert A still owns `ORD-100`).

**[B2] Critical (RL-2, RL-10) — JWT signing secret falls back to the database URL.**
`backend/app/core/security.py:50-52`: `_jwt_secret()` returns `settings.JWT_SECRET` via `getattr(..., None)` — but `JWT_SECRET` is **not a field on `Settings`** (`core/config.py:9-32`, grep: no match), so it always falls back to `settings.DATABASE_URL` (which embeds DB user/password/host). `.env.example` also never defines it.
*Impact:* anyone who obtains the DB connection string (logs, config dumps, a leaked `.env`, SSRF-to-metadata style mistakes) can forge a valid JWT for any user (`create_access_token`, `security.py:55-70`) and pass `GET /v1/auth/me` (`api/auth.py:97-113`). Today JWT gates only `/me` and the cosmetic frontend gate, which caps the blast radius — but the signup flow returns these tokens as *the* session credential, so the design intent is full auth. Rotating the DB password also silently invalidates all sessions (and vice-versa leaks are coupled).
*Fix:* add `JWT_SECRET: SecretStr` to `Settings` (required; startup fails if missing/too short outside a test env), delete the fallback:

```python
def _jwt_secret() -> bytes:
    return settings.JWT_SECRET.get_secret_value().encode("utf-8")
```

**[B3] Blocker (plan §4) — Refund agent can spend the 3-call real quota.**
`backend/app/services/refund_agent_service.py:49-55` calls `gateway.chat_completion(...)` with no mock-only guard. `gateway_service.py:99-112` reserves quota before every real-mode attempt. In `LLM_MODE=real`, each `POST /v1/agents/refund/resolve` burns one of the 3 lifetime attempts (on the policy-chosen real provider, since `mock-fast` matches no supported model). Plan §4 (lines 644–647, 672): refund-agent development/demo is mock-only and "Do not allow eval jobs or agents to spend the real-call quota." The eval runner already enforces this (`eval_runner_service.py:106-109`); the agent is the unguarded twin.
*Fix (mirror the eval guard):* at the top of `resolve_refund_case`, raise `ValidationError` when `settings.LLM_MODE != "mock"`, plus a test that monkeypatches real mode and asserts `reserve_real_provider_attempt` is never called. The global cap still bounds total damage to 3 — this is a gate violation, not an unbounded-spend hole.

**[B4] Blocker (demo) — "Generate Sandbox API Key" calls a non-existent endpoint; the real one is unauthenticated by design.**
Frontend: `frontend/src/App.tsx:166` posts to `/v1/eval/teams` with `{name, rpm_limit, budget_inr, token_budget}`. Backend reality: `POST /api/eval/team` (`api/evaluation.py:31`) accepting `{rpm, budget_inr, blocked_topics}` (`schemas/evaluation.py:7-9`). Three mismatches at once — path, proxy (`frontend/vite.config.ts:8-11` proxies only `/v1` and `/health`, so even the correct `/api/...` path would hit the Vite SPA fallback in dev), and payload field names (`rpm_limit` ≠ `rpm`; extra fields silently ignored by Pydantic).
*Security side:* the only working route to a fresh key is the unauthenticated eval hook, gated solely by `EVAL_ENDPOINTS_ENABLED` (default `False` in code `config.py:29` and `.env.example:19`; `True` in CI only, `.github/workflows/ci.yml:35`). If an operator enables it in a deployed environment to make the UI button work, **anyone on the internet can mint unlimited teams/keys** — an unbounded team-creation DoS and budget-free abuse vector. The gate must never be the product's onboarding path.
*Fix:* replace with an authenticated flow (see §6/M-S7): a JWT-authenticated "provision my workspace key" endpoint that derives the team from the logged-in user, or keep eval minting and document that the UI button requires the eval flag **and** fix path+proxy+payload together. Do not ship the flag-on deployment as the demo answer.

### Majors

**[M-S1] (RL-2, plan §1.5) Team API keys hashed with bare SHA-256 — no pepper/HMAC.**
`backend/app/core/security.py:14-16` vs plan line 172–173 ("SHA-256 / HMAC-SHA256 with a server-side secret"). Practical risk is low today because keys carry 24 urlsafe random bytes (`security.py:21`, ~192 bits) — a DB leak does not make rainbow/brute-force feasible. It is still a spec deviation and removes defense-in-depth if key entropy ever drops.
*Fix:* `hmac.new(pepper, raw, sha256).hexdigest()` with `API_KEY_PEPPER: SecretStr` in settings; dual-verify (old hash or new HMAC) during transition since raw keys are unrecoverable.

**[M-S2] Login/signup abuse surface: no rate limiting, user-enumeration oracles, weak password floor.**
`api/auth.py:82-88` (login attempts unlimited, no lockout/backoff); `:87` short-circuits `user is None or not verify_password(...)` so missing users skip the PBKDF2 work (timing oracle); `:54-55` signup returns a distinct "account already exists" error (enumeration); `:25-26` email is a bare `str` (no `EmailStr` validation) and password minimum is 6 characters.
*Fix:* per-IP + per-email throttling on login/signup (the app already has a sliding-window limiter pattern at `governance_service.py:31-55` to reuse), dummy-hash verify on missing users, uniform signup errors, `EmailStr`, password ≥ 12 (demo-acceptable) — effort M.

**[M-S3] (RL-7) Password hashing is CPU-blocking inside async handlers, at 100k iterations.**
`core/security.py:28,37` run synchronous `hashlib.pbkdf2_hmac` (100,000 rounds ≈ tens of ms of event-loop block) called directly from `async def signup/login` (`api/auth.py:67,87`). Combined with M-S2 (unlimited attempts), login becomes a cheap event-loop DoS. 100k PBKDF2-HMAC-SHA256 is also below current OWASP guidance (~600k).
*Fix:* `await asyncio.to_thread(hash_password, ...)` / `verify_password`, embed iteration count in the stored `salt$iters$hex` string, raise iterations for new hashes. S/M.

**[M-S4] Hand-rolled JWT: no revocation, no `iat`/`jti`, claims handling can 500, and JWT authenticates nothing else.**
`core/security.py:11,55-89`: 24 h hardcoded TTL, no revocation/logout (frontend "Sign Out" merely clears local state, `App.tsx:136-141` — the token stays valid), `decode_access_token` never checks the `alg`/`typ` header (it always HMAC-verifies, so the risk is limited, but the contract is home-grown), and `int(payload.get("exp", 0))` (`:87`) raises on non-numeric `exp`. `api/auth.py:109` does `uuid.UUID(str(claims["sub"]))` — a signed token without `sub`, or a non-UUID `sub`, raises `KeyError`/`ValueError` → generic 500. JWT is accepted by **no** resource route (all use API-key `get_current_team`; JWT reads happen only in `/me`), so the frontend gate (`App.tsx:395`) is cosmetic — anyone can set `localStorage.tomato_jwt` to unlock the UI (backend data endpoints still enforce API keys, so this is a UX-integrity issue, not a data bypass).
*Fix:* adopt a vetted JOSE library (PyJWT) with the B2 secret, short access TTL + refresh/revocation story, claim validation returning 401 (not 500) on malformed claims. M/L. Until then, at minimum wrap the `/me` claim parsing in try/except → `AuthenticationError`. S for the 500, M for the library swap.

**[M-S5] (plan §1.5/§6.9) Trace prompt previews bypass the strong redactor and pass through a weaker one on the original text.**
`api/gateway.py:61` takes `prompt_preview` from the **original** payload; `:86,:105` hand it to `emit_trace`. The gateway already built a guardrail-redacted copy (`gateway_service.py:143`) but the route doesn't use it for the preview. The trace-side redactor (`observability_service.py:18-35`) covers emails, Indian mobiles (`[6-9]\d{9}` only), upper-case PAN, Aadhaar and `sk-/gsk_/AIza` keys — but misses spaced/international phone formats, lower-case PAN, this app's own `tomato_sk_…` team keys, names, addresses and free-text secrets. Preview is truncated to 200 chars (`:35`) which limits, not eliminates, exposure (a phone/email early in the message survives truncated).
*Fix:* emit previews from the sanitised request (route needs the gateway to return/attach it), and extend `_SECRET_PATTERNS` with `tomato_sk_` + reuse `guardrails_service.redact_pii` as the single implementation. S.

**[M-S6] Unbounded request payloads (memory/storage DoS by any authenticated key).**
`schemas/chat.py:58-64`: `messages` has no `max_length`, message `content` unbounded, `tools` unbounded, `max_tokens` has `ge=1` but no ceiling. Same pattern in `schemas/prompt.py:9` (prompt `content` no max) and `schemas/eval_runner.py:15` (dataset items unbounded count/length). No body-size middleware in `main.py`. A single key can POST gigabyte-scale JSON / store megabyte prompts and eval datasets.
*Fix:* `Field(..., max_length=N)` / `max_items` on messages, content, tools, items; a body-size limit middleware. S.

**[M-S7] Frontend stores long-lived credentials in `localStorage`; no key rotation exists anywhere.**
`App.tsx:33,40,89-101` persists JWT + API key to `localStorage` (survives browser restarts, readable by any future XSS). There is currently **no XSS sink** (grep: no `dangerouslySetInnerHTML`; the only `innerHTML` is a static `""` clear at `GatewayTopology3D.tsx:85`), so today's risk is latent — but the API key never expires and cannot be rotated/revoked via API (grep `backend/app` for rotate/revoke/keys routes: none; revocation is a manual DB `is_active` flip).
*Compounding demo bug:* login returns no API key (`api/auth.py:91-94`) and the frontend only sets one when present (`App.tsx:124-126`). A returning user on a fresh browser signs in successfully, lands in the console with an empty key, and is offered only the broken B4 button.
*Fix:* (a) add an authenticated key-rotation endpoint (`POST /v1/auth/api-key/rotate`, JWT-required, returns new raw key once, deactivates old); (b) keep the access JWT in memory, API key in `sessionStorage` at most; document the tradeoff. M.

**[M-S8] Budget enforcement is check-then-act with an unprojected INR leg; RPM/cache are process-local.**
`governance_service.py:77-87`: token budget projects estimated tokens, but the INR check only tests already-recorded spend (`used_inr >= budget_inr`) — one expensive request (or N concurrent ones) overshoots arbitrarily before the next request is refused. `SlidingWindowRateLimiter` (`:31-55`) and the semantic cache (`semantic_cache.py:89`) are in-memory per process: with >1 uvicorn worker or multiple replicas, RPM and cache isolation still hold per-process but limits multiply. Acceptable for the single-process demo; must be called out before Phase-5 deployment.
*Fix (pre-Phase-5):* project INR from the same token estimate × provider rate; move RPM (and ideally cache) to PostgreSQL/Redis or document the single-worker constraint in the deployment config. M.

### Minors

**[m-S1] Client-trusted `X-Request-ID` is unbounded and longer than the columns it is stored in.**
`main.py:60` echoes any client header verbatim; it lands in `String(64)` columns (`models/trace.py:17`, `models/usage_record.py:33`, `models/real_provider_quota.py:38`). >64 chars → trace insert fails (worker logs and drops, `observability_service.py:131-136`) and `record_usage` commit failure surfaces as a 500 *after* a successful provider call (`gateway_service.py:188-198` is inside a `try` that only catches `ProviderError`). In real mode the same applies to the quota ledger insert (fails closed, but as a 500).
*Fix:* accept only `^[A-Za-z0-9_-]{1,64}$`, else generate. S.

**[m-S2] Error-shape inconsistency + team UUIDs embedded in error messages.**
Central handler shape is `{error, detail, request_id}` (`main.py:98-105`), but `health.py:34-37` and `evaluation.py:23` raise raw `HTTPException` → Starlette `{detail}` shape with no `request_id`. Several `NotFoundError` messages embed the caller's team UUID (`refund_tools.py:21`, `eval_runner_service.py:120,183`, `prompt_service.py:71,147`) — low sensitivity (own-team ID, also present in trace responses), but unnecessary.
*Fix:* register an `HTTPException` handler producing the central shape; drop UUIDs from messages. S.
*Positive note:* the catch-all handler leaks nothing (`main.py:127-142` generic 500) and validation errors are sanitised (`:108-124`) — verified good.

**[m-S3] No security headers; `/docs` + `/openapi.json` exposed in every environment.**
`main.py:38-51`: FastAPI defaults (docs/openapi on) and CORS-only middleware. No `X-Content-Type-Options`, CSP, HSTS, or frame options anywhere (grep clean). CORS itself is correctly origin-allowlisted to localhost dev origins (`:47`) — fine for dev, must be re-pointed per deployment.
*Fix:* disable docs/openapi when `APP_ENV=production`; add a small headers middleware (backend) and CSP at the frontend serving layer. S.

**[m-S4] `.env.example` ships `DEBUG=true`, and DEBUG turns on SQLAlchemy echo.**
`.env.example:3` + `db/session.py:13` (`echo=settings.DEBUG`). Code default is safe (`config.py:14` `DEBUG=False`), but an operator copying the example verbatim logs bound SQL parameters — including emails and password hashes on signup inserts — to stdout. Also missing from `.env.example` vs `config.py`: `SEMANTIC_CACHE_THRESHOLD/TTL` drift, and the (missing) `JWT_SECRET`/`API_KEY_PEPPER` from B2/M-S1.
*Fix:* example `DEBUG=false`; fail startup if `APP_ENV=production and DEBUG`. S.

**[m-S5] Signup 500s on duplicate full names and on the email-exists race.**
Team name is globally unique (`models/team.py:21`) and signup derives it from the display name (`api/auth.py:57`) — the second "Praveen Kumar" to sign up hits an uncaught `IntegrityError` at flush/commit (`:59,71`, no try/except) → 500. Same for concurrent duplicate-email signups (check-then-insert at `:53-71`).
*Fix:* suffix team names with a short UUID; translate `IntegrityError` → `ValidationError` (with rollback). S.

### Verified positive controls (re-checked this audit)

- Keys: `secrets.token_urlsafe(24)` generation (`security.py:21`), hash-only storage with indexed unique hash (`models/api_key.py:27`), raw key returned exactly once (signup `auth.py:78`, eval team `evaluation.py:40`), constant-time compares for passwords and JWT signatures (`security.py:38,81`).
- AuthZ: every resource route (23 routes total, grep-verified) sits behind API-key auth except health, the gated eval hooks, and the new auth trio; team always from key (`authentication.py:41-52`); prompts/evals/traces/refund/cache/metrics queries all carry explicit `team_id` filters (spot-verified `prompt_service.py`, `eval_runner_service.py:113-117,173,180`, `observability_service.py:182-183,226`, `refund_tools.py:12-19`).
- Quota: see Executive summary. Client params cannot override mode/flags (no such fields exist in `schemas/chat.py`; settings are server-side only).
- Injection/SSRF: parameterized SQL everywhere; provider base URLs are constants (`gemini.py:34`, `groq.py:31`); Gemini model enters the URL only after routing restricts it to `supported_models` (`routing_service.py:43-50`); API keys travel in headers, never URLs (`gemini.py:129`, `groq.py:122`).
- Frontend: no dynamic `href`/`src`, no `window.open`/`location` sinks (grep clean); prompt/order names render as React text (auto-escaped).

---

## 4. Clean-code findings

Skill basis: `.agents/skills/clean-production-python` (RL-1…RL-12, EX/FN/CM/SD rules). Deterministic audit run: `audit.py app tests` → **58 files, 26 minor, 0 blocker/major** (details in §7). Findings below integrate those results with manual review; duplicates between plan-acceptance and red-line issues are merged into single findings.

### Backend

**[M-C1] (EX/RL-9) Provider adapters don't wrap parse/JSON failures — malformed upstream bodies become raw 500s with no fallback and a stuck quota ledger row.**
In all three adapters the try/except covers only the HTTP call; `resp.json()` decoding and `_parse_response` run outside it: `gemini.py:125-144` (parse at `:146-194` assumes dict shapes, `int()` conversions at `:171-172`), `groq.py:118-136` (parse at `:66-105`, `int()` at `:101-103`), `mistral.py:88-103`. A 200-with-garbage raises `JSONDecodeError`/`KeyError`/`AttributeError`/`ValueError`, which `_invoke_provider` (`gateway_service.py:123`) and the fallback loop (`:202`) don't catch (they catch only `ProviderError`) → no fallback, breaker not recorded, generic 500 from `main.py:127-142`, and in real mode the reserved ledger row stays `outcome="reserved"` forever (quota correctly consumed, audit trail incomplete).
*Fix:* widen each adapter's try to include decode+parse, translating to `ProviderError(..., 502) … from exc`:

```python
try:
    async with httpx.AsyncClient(timeout=self._timeout) as client:
        resp = await client.post(url, headers=..., json=payload)
        resp.raise_for_status()
        data = resp.json()
    return self._parse_response(data, model)
except httpx.TimeoutException as exc: ...
except (ValueError, KeyError, TypeError, AttributeError) as exc:
    raise ProviderError("Gemini returned an unreadable response", status_code=502) from exc
```

Plus fake-httpx adapter tests (success, tool call, timeout, HTTP error, garbage 200) — none exist today (M-T2).

**[M-C2] Trace metadata is fabricated via `getattr` defaults on a schema that has none of those fields.**
`api/gateway.py:95,99,101-103`: `getattr(resp, "provider", "mock")`, `cost_inr→0.0`, `cache_hit/fallback→False`, `retry_count=0` hardcoded. `schemas/chat.py:83-91` `ChatCompletionResponse` has no such attributes, so provider distribution is always `{"mock": n}`, spend always 0, cache-hit and fallback rates always 0 on the chat path (latency *is* now measured, `gateway.py:62,90` — a genuine improvement over the Dec-24 reports). Same pattern in the agent: `refund_agent_service.py:68,77-80` → `gateway_provider` in the API response is always `"mock"`. Dashboard p50/p95 now work for non-stream requests; streams emit no trace at all (stream branch returns before any emit, `gateway.py:39-60`).
*Fix:* have `GatewayService` return a small result envelope `(response, provider_name, model_name, cache_hit, fallback_used, retry_count)` measured inside the provider loop; emit from it in both routes; emit a stream trace at stream end. M.

**[m-C1] (EX-3/RL-9, audit EX005) Log-and-raise duplication in auth/team services.**
`services/authentication.py:25-34` and `services/team_service.py:31-40` log (warning/error with `exc_info=exc`) and re-raise; the central handler then logs again (`main.py:83-97`). `audit.py` flags both as EX005 Minor. Carried item from Dec-22–24 reports — still open.
*Fix:* delete the service-level logs; let the boundary handler log once. The `except Exception: logger.error(...); raise` blocks add no translation value — remove entirely (repository layer already translates where it matters, see m-C6). S.

**[m-C2] (RL-8) Unbounded in-memory growth: cache entries, rate-limiter buckets, dashboard load-all.**
`semantic_cache.py:157` appends without any per-team cap (expiry pruned only on that team's next lookup/store, `:93-97`); `governance_service.py:36-55` never evicts emptied per-key deques; `observability_service.py:184` loads *every* trace row for the team into Python to compute aggregates. The trace queue is the honourable exception (bounded 1000 with logged drop, `:57,99-102`).
*Fix:* cap entries per team (e.g. 500, evict oldest), drop empty buckets on prune, push spend/token/count aggregates into SQL (`func.sum/count`) and only fetch latencies (or approximate percentiles in SQL). M.

**[m-C3] Dead code: Mistral adapter, Lookup models, duplicate blocked-topic checker.**
`providers/mistral.py` (181 lines) is never instantiated — `factory.py:27` returns only Gemini/Groq in real mode — yet `routing_service.py:20` catalogues a `mistral` provider that chaos validation then rejects as unknown (`gateway_service.py:73-75`). `models/lookup.py` models+migration exist with zero service/route usage (grep: only `models/__init__.py` re-export). `GatewayService._check_blocked_topics` (`gateway_service.py:58-68`) duplicates `guardrails_service.check_blocked_topics` and is never called (grep: definition only).
*Fix:* delete all three, or wire Mistral into the factory deliberately (it would then need quota treatment — cap is Google+Groq per plan; another reason to delete). S.

**[m-C4] (FN-1/FN-2/FN-3) Oversized functions and parameter lists (audit.py).**
`create_chat_completion` 80 lines / 6 params (`api/gateway.py:28`), `stream_chat_completion` 8 params (`gateway_service.py:253`), `chat_completion`/`prepare_stream` 6 params (`:151,:212`), `run_evaluation` 75 lines (`eval_runner_service.py:94`), `resolve_refund_case` 84 lines (`refund_agent_service.py:11`). The gateway route also contains trace-emission business logic (`gateway.py:61-107`) that belongs in the service.
*Fix:* introduce a `ChatContext`/`TraceContext` dataclass for the repeated `(team, db, request_id, api_key_id)` bundle; move emit-trace decisions into `GatewayService` (which also fixes M-C2 properly). M.

**[m-C5] Governance skips are silent.**
`governance_service.py:64-67` (`check_team_budgets` returns unseen when `db is None` or team id isn't a UUID) and `:103-106` (`record_usage` same) — no log line. Carried "governance-skip logging" item from prior passes; still open. In production wiring `db` is always passed, so this is a test-fake trap rather than a live hole — but silent budget-skip is exactly how a future refactor loses enforcement unnoticed.
*Fix:* `logger.warning("budget check skipped: ...")` on those paths. S.

**[m-C6] Repository error translation is half-done.**
`team_repository.py:58-60` translates `SQLAlchemyError → AppBaseException(503)` with rollback for `create_team_with_key` ✅, but `get_active_team_by_key_hash` (`:17-26`) lets raw SQLAlchemy errors propagate into `authentication.py`'s generic catch → untranslated 500 (no leak thanks to `main.py:127-142`, but layering is inconsistent — carried item, still open).
*Fix:* wrap the read the same way (`raise AppBaseException(...) from exc`). S.

**[m-C7] (RL-11) Bare `dict`/`Any` across provider-parse boundaries.**
`gemini.py:146` `_parse_response(self, data: dict, ...)` (bare dict), `groq.py:66-94` `dict[str, Any]` chains, `security.py:73` public `decode_access_token -> dict[str, Any] | None`. All internal/adapters-only — no `Any` reaches service public APIs (verified by audit + grep) — so this is Minor, not the Major it was in earlier passes. `mypy app` is currently green (system interpreter, §7), which keeps this honest.
*Fix when touching M-C1:* type payloads with small `TypedDict`s. S.

**Clean-code positives (backend):** consistent `AppBaseException` hierarchy with stable codes (`core/exceptions.py:1-81`); chained raises where implemented (`health.py:37`, `gemini.py:76`); worker failures logged with `logger.exception` and the loop survives (`observability_service.py:133-136`); single settings object, no second logging/error framework introduced by the new auth code (it reuses both — good); timezone-aware UTC everywhere (grep clean for naive `datetime.now()`); no banner/divider comments in `app/` (audit CM007 hits are all in tests, see Nits).

### Frontend (TypeScript/React)

**[M-C3] `App.tsx` is a 977-line God component.**
One component owns auth, theme, health polling, and all six screens with ~25 `useState`s (`App.tsx:28-81`) plus a dozen fetch handlers (`:103-377`). Every state change re-renders the whole tree (including the always-mounted `GatewayTopology3D` on two tabs). This is now the single biggest frontend maintainability risk and the direct cause of M-C4.
*Fix:* split by tab (`screens/GatewayScreen.tsx`, `ObservabilityScreen.tsx`, …) each owning its state, with a small `useApi` hook + auth context for `apiKey/jwt/busy/toast`. Decomposition suggestion is mechanical: handlers already map 1:1 to screens. L (but low-risk, no behaviour change needed).

**[M-C4] Stale-closure bug: clicking a prompt template loads the *previous* prompt's versions.**
`loadPrompts` is a `useCallback` closing over `selectedPrompt` (`App.tsx:230-241`); the template button does `setSelectedPrompt(p.name); void loadPrompts();` (`:821-824`) — the callback still holds the old name, so versions shown belong to the previously selected prompt. Same pattern after create (`:262-263`).
*Fix:* `loadPrompts(name)` taking the name explicitly (also removes the callback dep). S.

**[m-C8] Frontend fetch hygiene: one global `busy`, no timeouts/aborts, unencoded path params, duplicated raw fetch.**
(a) Single `busy` boolean (`:45`) drives `loading={busy}` on every button — any in-flight call spins and disables all of them, and overlapping calls race the boolean. (b) No `AbortController` anywhere (grep clean) — `apiFetch` (`api.ts:10-35`) and health polling (`App.tsx:143-153`, 15 s interval) can hang/pile up indefinitely. (c) Path params interpolated raw: `/v1/prompts/${selectedPrompt}/…` (`:235,276`), `/orders/${orderId}` (`:340,353`) — a prompt name containing `/` or `?` breaks the route (own-team only, hence Minor). (d) Auth submit bypasses the shared `apiFetch` helper with a hand-rolled `fetch` (`:113-121`), duplicating error handling.
*Fix:* per-action pending keys (or a tiny `usePending` set), `AbortSignal.timeout(…)` in `apiFetch`, `encodeURIComponent` on all path params, route auth through `apiFetch` (it needs a no-key mode — `apiKey=""` already works since the header is conditional, `api.ts:20-22`). M.

**[m-C9] Accessibility gaps in an otherwise labelled UI.**
Good: inputs carry `aria-label`s, `:focus-visible` styling exists (`index.css:55-58`), toasts are `aria-live` (`UI.tsx:91`), error banner is `role="alert"` (`App.tsx:552`), 3D honours `prefers-reduced-motion` (`GatewayTopology3D.tsx:67-70`). Gaps: trace rows are clickable `<tr onClick>` with no keyboard path (`App.tsx:757-761`); the health badge is a clickable `<span onClick>` (`:510-518`); `Modal` (`UI.tsx:61-86`) has no Escape-to-close, focus trap, or backdrop click; the 3D canvas container's `aria-label` sits on a non-focusable `div` (`GatewayTopology3D.tsx:242`).
*Fix:* make rows/buttons real `<button>`s or add `tabIndex`+keydown; Esc handler + initial focus in `Modal`. S/M.

**[m-C10] 3D component lifecycle + misc frontend nits bundled here.**
`GatewayTopology3D` effect depends on `[enabled, activePulse]` (`:209`) where `activePulse = busy` — every request start/end tears down and recreates the entire WebGL scene/renderer. Cleanup itself is exemplary (dispose geometries/materials/renderer, remove listeners, `:199-208`). `container.innerHTML = ""` (`:85`) is a static clear (not a sink) but linters will flag it forever; `container.replaceChildren()` says the same thing safely. `CodeBlock` clipboard write has no `.catch` (`UI.tsx:43-46`) — "Copied" shows even when clipboard permission is denied. Toast/clipboard timers never clear on unmount (`App.tsx:86`, `UI.tsx:46`). `@types/three` sits in `dependencies` instead of `devDependencies` (`package.json:12`). Theme state casts unchecked storage (`App.tsx:31`).
*Fixes:* read `activePulse` via a ref inside the animation loop (effect deps → `[enabled]` only); `replaceChildren()`; clipboard `.catch` → error toast; move `@types/three`; validate stored theme. S each.

**Clean-code positives (frontend):** shared `apiFetch` + typed `ApiError` (`api.ts:1-35`) used by nearly all calls; fully typed domain models with no `any` in `types.ts` (grep clean; `unknown` for prompt metadata is correct); `Button loading` both spins and disables (`UI.tsx:20-23`); `SkeletonRows`/`EmptyState` components exist and are used (`UI.tsx:101-129`, `App.tsx:562-572,671-672`); `tsconfig` is `strict: true` (`tsconfig.json:14`); no `console.*`, no commented-out code blocks, no TODOs in `frontend/src` (grep clean). No lint script exists to enforce any of this going forward (`package.json:6-10` — only dev/build/preview; see M-T2).

### Nits (grouped, 1 entry)

- (CM-7/CM-8) Decorative banner comments throughout `tests/test_phase3_governance_cache_guardrails.py` — `audit.py` flags 16 CM007 hits (`:110,112,151,153,…`). Tests-only; delete the banners.
- `exc_info=exc` idiom (`main.py:89`, `authentication.py:29,33`, `team_service.py:35,39`, `gateway_service.py:204`, `health.py:33`) works on CPython 3.12 (logging accepts an exception instance) but diverges from the skill's `exc_info=True`-inside-`except` convention; normalise when touching m-C1. (Not a functional bug — verified the pattern is not the source of any 500 path.)
- `# pylint: disable=duplicate-code` file headers (`models/usage_record.py:1`, `models/lookup.py:1`) — suppressing the symptom; moot if m-C3 deletes lookup, and worth a shared mixin/base tweak for usage_record if kept.
- `frontend/README.md:1-3` still describes the dashboard as "upcoming" while a full console exists — either replace with real docs or delete (see §2 Phase 6).

---

## 5. Reliability / ops

- **Timeouts (mostly good):** provider httpx clients explicit (`gemini.py:126`, `groq.py:119`, `mistral.py:89`, default `REQUEST_TIMEOUT_SECONDS=30` `config.py:30`); DB pool/connect timeouts (`db/session.py:15-18`); readiness probe `wait_for(..., 3.0)` (`health.py:27`). Gaps: trace persistence has no timeout (`observability_service.py:105-125` — a hung DB stalls the worker loop, queue then drops at 1000 with a warning, acceptable degradation but silent-ish); no per-query statement timeout; frontend fetches have none (m-C8).
- **Trace pipeline:** bounded queue (1000) + drop-with-warning ✅; worker survives persist failures ✅; lifespan starts worker and flushes before stop (`main.py:29-35`) — flush and worker concurrently drain the same queue on shutdown; each payload is taken exactly once (`get_nowait`/worker `get`), so worst case is ordering noise, not loss/duplication. Queue is module-scope `asyncio.Queue` (`observability_service.py:57`) — bound to the creating loop; tests that run multiple loops in one process have historically tripped on this (Dec-24 rereview2), though this pass's suite ran clean (§7). Creating the queue inside lifespan would remove the class of failure. Minor.
- **Repo hygiene — tracked build artefacts (Major, counted in §8 P1):** `git status` shows `frontend/dist/**` and `frontend/node_modules/**` as tracked-modified/deleted plus untracked fragments (`three/`, `@dimforge/`, …) — i.e. both trees are committed to git. Root `.gitignore:1-28` has **no** `node_modules/`, `dist/`, `.mypy_cache/`, or `.ruff_cache/` entries (and there are no nested `.gitignore` files in `backend/` or `frontend/`). Consequences: multi-megabyte binary churn in every frontend commit, stale-dist-served risk, and `three.js` upgrades landing as thousands of file diffs. Fix: add ignores, `git rm -r --cached frontend/dist frontend/node_modules`, commit the index cleanup. (Exact tracked-file count unverifiable this session — `git ls-files | Measure-Object` was shell-denied; the tracked status itself is proven by the M/D entries in `git status`.)
- **Dependencies:** backend `requirements.txt:1-16` is all `>=` lower bounds with no lockfile and dev tools (pytest/ruff/mypy/black/pylint/pre-commit) mixed into the runtime list — reproducible deploys will drift; a production image built from it carries the whole toolchain. Frontend `package.json:11-23`: react 18.3, three ^0.188, vite ^5.4 with a lockfile present (`package-lock.json` exists) — better. No known-vulnerable pins identified by inspection (versions are recent); a real audit (`pip-audit`/`npm audit`) was out of scope and network-free inspection only — **unverifiable from this session** (npm shell commands denied, §7).
- **CI/CD:** `.github/workflows/ci.yml` has a real PostgreSQL 16 service with health checks ✅, pinned `LLM_MODE=mock` ✅ (insulates CI from the local-env trap in §7), ruff ✅ — but (a) ruff currently **fails** on the new auth file (M-T1), (b) pytest excludes the only real-DB repository test (`ci.yml:55` `-k "not test_real_team_repository_and_alembic_postgres"`), (c) no mypy step, no `audit.py` step, no frontend job at all (no `tsc`/build), (d) no explicit fail-on-skip (`--cta`/`-rA` absent; pytest's default exit code does fail on test failures, which is adequate — the gap is coverage, not the flag). Actions are tag-pinned (`@v4/@v5`), acceptable.
- **Deployment artefacts:** none. No `Dockerfile`, no `docker-compose.yml` (glob clean) despite the plan's target structure (`plan:740`). `docs/deployment/deployment-process.md` is a 3-step stub. The trace "worker" is an in-process asyncio task (fine single-process; Phase 5's "workers/queue" integration is this plus a second process claim that doesn't exist yet).
- **Migrations:** chain is linear with a single head — `fbcf0f26255e → 76704c0133ff → 974ce1b42630 → a02e6a1ad9d6 → 56bf736c9b39 → a5ced5b55722` (grep-verified `down_revision` links). Phase-4 migration content = 7 tables ✅ (see correction note at top). Users migration matches the model (unique email index `ix_users_email`, FK to teams, `a5ced5b55722:24-34` vs `models/user.py:16-24`; minor drift: no `server_default` for `created_at`, no index on `team_id` — ORM default covers inserts, acceptable). **Executed-ness: never proven by tests/CI** — fixtures use `Base.metadata.create_all` (M-T2). Whether the live dev DB reached head via Alembic is unverifiable here (no DB inspection performed; §9).

---

## 6. Frontend UX findings — what the redesign fixed vs what remains

Verified against current `frontend/src/App.tsx` (977 lines), `components/UI.tsx`, `components/GatewayTopology3D.tsx`, `api.ts`. The 2026-12-27 browser-simulation notes from the parent session (default key `tomato-dev-key` → 401s, silent observability/prompt failures, eval smoke hardcoded `version_a=version_b=1`, refund `ORD-100` 404 for a fresh team) were treated as claims to re-check in code, not as facts.

### Fixed by the redesign (verified in current code)

- **Default fake key gone.** Initial API key is `""` from storage (`App.tsx:40`); grep for `tomato-dev-key` in `frontend/src` and `frontend/dist`: no matches. The old literal-default-key 401-storm cannot recur from this code path.
- **Errors are no longer silent (mostly).** Central `errorBanner` (`role="alert"`, `:552-560`) + toast stack (`:83-87`, `UI.tsx:88-99`) with per-handler catches replacing the old swallow-and-render-empty pattern; 401s get a specific message and clear the stored key (`api.ts:25-28`, `App.tsx:158`).
- **Loaders exist.** `Button loading` spinner+disable (`UI.tsx:20-23`) wired through chat/observability/prompts/evals/refund/auth actions.
- **Empty/loading states exist.** "Get Your Sandbox API Key" empty state when no key (`App.tsx:562-572`), `SkeletonRows` while observability first-loads (`:671-672`).
- **Eval defaults sane now.** `versionA=1, versionB=2` (`:72-73`), not 1-vs-1 — though see remaining item (hardcoded dataset) below.
- **Refund seed path exists in UI.** "Seed Demo Orders" button (`:901-903`) before lookup/resolve — the old "ORD-100 404 with no way to create it" dead end is gone (but the button is B1's trigger).
- **Observability is a dashboard now.** KPI cards (total/p50/p95/error/cache/quota bar, `:675-700`), provider-distribution bars (`:702-719`), trace filter + expandable rows (`:736-780`).
- **Prompt promotion has a confirmation modal** (`:955-972`) instead of one-click promote.

### Remains broken / missing (verified in current code)

1. **Sandbox-key button dead-end (B4).** `/v1/eval/teams` + wrong payload + missing `/api` proxy. This is the *only* recovery path offered by the no-key empty state (`:567-570`) and the home hero (`:588-590`) — first-run experience for a keyless visitor is a guaranteed error banner (which, to its credit, now at least displays).
2. **Login strands users without a key (M-S7).** Signup provisions a key; login cannot return one (hash-only) and no rotation endpoint exists. Fresh-browser returning user → authenticated but keyless console → dead-end button. The JWT gate itself is cosmetic (M-S4): an expired 24 h JWT in `localStorage` still opens the console, and a 401 clears the API key but **not** the JWT (`App.tsx:158`), leaving a zombie session that looks signed-in while every call fails.
3. **Gateway playground is a fraction of the backend.** Single-turn prompt box only: no streaming toggle/SSE consumption, no tools editor, no chaos header, no system-message or multi-turn input, model dropdown labels that don't match routing reality (§2). Backend SSE/tool paths are untestable from the UI — a demo presenter cannot show the two headline Phase-2 features without curl.
4. **Eval screen is still a smoke script, not a runner.** Every "Run A/B" creates a brand-new hardcoded dataset (`hello→mock`, `refund→refund`, `:306-315`); there is no dataset builder/list-picker, no choosing an existing prompt's versions from data (free-number inputs `:859-883` against whatever prompt the Prompts tab last touched), and results show only `evalRuns[0]` as raw JSON (`:888`) — no accuracy/latency/cost comparison table, no history beyond a count line (`:889-893`). A fresh team with one prompt version fails at version B=2 with a banner error.
5. **Prompt screen selection bug (M-C4)** makes the versions panel show the wrong template's versions after a click — deeply confusing in a live demo.
6. **Observability spend/tokens still raw JSON** (`:722-727` `CodeBlock`), no per-team spend card (the API is team-scoped so it's a single-team number — present it as one), empty trace table renders no empty-state row, and trace `provider` will display `"mock"` for everything until M-C2 is fixed — including in the refund result badge (`:945`, fed by the same fabricated field).
7. **Stale 3D copy.** The topology card advertises "auto/fast/strong" routing (`GatewayTopology3D.tsx:48`) — team policies are `cheapest/fastest/best_quality`; there is no "strong" policy. Cosmetic, but it's on the landing screen of the demo.
8. **Remaining silent-catch pockets:** version loads swallow to `[]` (`App.tsx:235`), post-seed lookup swallows to `null` (`:340`) — failures there present as "nothing happened".

---

## 7. Tooling evidence (exact) + test-coverage gaps

Environment note: local `backend/.env` contents were **not read** (per audit rules). Because a Dec-24 review recorded this machine's env loading `LLM_MODE=real` at import (and the suite then attempted a real Gemini call), all pytest execution below was explicitly mock-pinned via process env, which takes precedence over the env file in pydantic-settings. **0 real provider calls were made by this audit.**

| Command (workdir) | Result |
|---|---|
| `.venv\Scripts\ruff.exe check .` (`backend/`) | **FAIL — 3 errors**: `app/api/auth.py:77` E501, `app/api/auth.py:93` E501, `scripts/load_test_streaming.py:13` E501 (all lines 103 > 100) |
| `.venv\Scripts\ruff.exe check app tests` (`backend/`) — the CI scope (`.github/workflows/ci.yml:52`) | **FAIL — 2 errors**: `auth.py:77`, `auth.py:93` E501. **CI would go red the moment the untracked auth files are committed.** |
| `python -m mypy app` (`backend/`, system interpreter) | **PASS** — "Success: no issues found in 52 source files". Caveat: `.\.venv\Scripts\mypy.exe` does **not exist** in the venv (verified: CommandNotFound) despite `mypy>=1.11.0` in `requirements.txt:13` — so venv-local `mypy` is unavailable; the green result is from the system Python's mypy against `pyproject.toml:15-17` config. Treat as "type-check clean, toolchain inconsistently installed". |
| `.venv\Scripts\python.exe ..\.agents\skills\clean-production-python\scripts\audit.py app tests` (`backend/`) | **58 files audited: 0 blocker/major, 26 minor** — FN002 oversized functions ×4 (`gateway.py:28`, `eval_runner_service.py:94`, `refund_agent_service.py:11`, `test_phase4.py:108`), FN003 param counts ×4 (`gateway.py:28`, `gateway_service.py:151,212,253`), EX005 log-and-raise ×2 (`authentication.py:32`, `team_service.py:38`), CM007 banner comments ×16 (`test_phase3_*.py`). |
| `$env:LLM_MODE='mock'; $env:ALLOW_REAL_PROVIDER_CALLS='false'; $env:EVAL_ENDPOINTS_ENABLED='true'; .\.venv\Scripts\python.exe -m pytest -q` (`backend/`) | **47 passed, 0 failed, 0 skipped** (1 warning: starlette TestClient deprecation; 3.70 s). Mock-pinned as described above. |
| `npm run build` (`frontend/`) | **NOT RUN — shell permission denied** for `npm`/`tsc` invocations in this session (repeated attempts). Build script exists (`package.json:8`, `tsc && vite build`). A built `frontend/dist` is present in the tree (from a prior build), but build-pass status for the *current* sources is **unverifiable** here. |
| lint (`frontend/`) | **No lint script exists** (`package.json:6-10`: only `dev`, `build`, `preview`) — not run because there is nothing to run. No ESLint config found. |
| `git status/log` | Worked (single simple commands). Compound/piped commands (`git branch`, `Get-Date`, `git ls-files \| …`, `npm …`) were permission-denied intermittently/consistently — noted where relevant. HEAD = `6a0bff0` "feat(ui): add interactive 3D Three.js gateway pipeline topology"; current branch name **unverifiable** (denied). |

**[M-T1] Ruff gate is red on the new auth code** (`auth.py:77,93` E501; also `scripts/load_test_streaming.py:13` under `ruff check .`). Two-line fix, but it is exactly the files this audit must flag as uncommitted-yet-CI-breaking. Fix before committing auth.

**[M-T2] Coverage gaps that let the above ship unnoticed (RL-12):**
- **Zero tests for the entire new auth layer** — grep `backend/tests` for `auth/signup|auth/login|create_access_token|hash_password|JWT`: no matches. Signup/login/me, password verify, JWT expiry/tamper, duplicate-email, duplicate-team-name (m-S5) all untested.
- **Migrations-from-empty never executed:** integration fixtures build schema via `Base.metadata.create_all` after `drop_all` (`tests/test_phase4.py:22-27` — the only `drop_all` in the suite; note this fixture also `engine.dispose()`s the shared engine at `:27`), and CI explicitly excludes the one real-DB repository test (`ci.yml:55`). That excluded test itself (`test_security_and_health.py:240-285`) never runs Alembic — it assumes a pre-migrated DB. Net: a broken migration chain would pass every automated gate. *Operational warning:* because fixtures `drop_all` against the configured `DATABASE_URL`, running the suite pointed at a dev DB destroys its contents and recreates empty tables from current models (this audit's pytest run did exactly this to the local dev DB — re-seed demo team/orders if the running demo feels empty).
- **No cross-team seed test** (B1 would have been caught), **no agent-real-mode-refusal test** (B3), **no provider-adapter tests** with fake httpx (M-C1's garbage-200 path untested), **no trace-metadata assertions** beyond shape (M-C2 passes vacuously with `"mock"`).
- **No frontend tests at all** — no test script, no vitest/playwright/testing-library in `package.json:17-23`. M-C4's stale-closure bug is the kind a single component test pins down.
- Existing suite structure: 47 tests across 6 files (`test_gateway`, `test_health`, `test_phase3_*`, `test_phase4`, `test_providers_resilience`, `test_security_and_health`), hand-rolled fakes duplicated per file (no `conftest.py`) — gateway tests override dependencies with fakes (`test_gateway.py:109-139`) while phase3/4 tests use the real DB; both styles are legitimate, but the duplication is why a shared `conftest` with mock-pinning (env defaults before app import) is overdue — it would also have prevented the Dec-24 real-mode incident class.

---

## 8. Remediation roadmap

Effort: S = hours, M = a day-ish, L = multi-day. Ordered within each tier by risk-reduction.

### P0 — before any demo or deploy

| # | Fix | Effort | Files |
|---|---|---|---|
| B1 | Stop seed ownership theft: composite PK `(team_id, order_id)` migration; seed skips any existing row; two-team regression test | S | `models/refund.py`, new migration, `api/refund_agent.py:94-104`, `tests/test_phase4.py` |
| B2 | Real `JWT_SECRET: SecretStr` setting (required, min length), delete `DATABASE_URL` fallback; add to `.env.example` | S | `core/config.py`, `core/security.py:50-52`, `backend/.env.example` |
| B3 | Mock-lock the refund agent (mirror `eval_runner_service.py:106-109`) + test asserting no quota reserve in real mode | S | `services/refund_agent_service.py:11-21`, tests |
| B4 | Fix demo-key flow end-to-end (choose one): **recommended** JWT-authenticated key-provision/rotate endpoint + frontend calls it (path/proxy/payload aligned, add `/api` to vite proxy if eval path is kept); never ship `EVAL_ENDPOINTS_ENABLED=true` as the onboarding mechanism | M | `api/auth.py` (new route), `frontend/src/App.tsx:163-184`, `frontend/vite.config.ts:8-11` |
| M-T1 | Wrap `auth.py:77,93` lines (ruff green on `app tests` and `.`) | S | `api/auth.py`, `backend/scripts/load_test_streaming.py:13` |
| M-S7(demo half) | Login flow: after login, if no stored key, surface the rotation/provision action (B4 endpoint) instead of the dead button; clear JWT as well as key on 401 | S | `frontend/src/App.tsx:122-141,158`, `api.ts:25-28` |
| M-C4 | `loadPrompts(name)` explicit-arg fix (stale selection) | S | `frontend/src/App.tsx:230-241,262-263,821-824` |

### P1 — before Phase 5 (deployment)

| # | Fix | Effort | Files |
|---|---|---|---|
| M-C1 | Wrap provider decode+parse → `ProviderError(502) from exc` in Gemini/Groq; add fake-httpx adapter tests (success/tool/timeout/HTTP/garbage-200) | M | `providers/gemini.py:125-145`, `providers/groq.py:118-137`, tests |
| M-C2 | Gateway result envelope (provider/model/cache/fallback/retry measured in-loop); emit stream-end traces; agent uses envelope | M | `services/gateway_service.py`, `api/gateway.py:61-107`, `services/refund_agent_service.py:68-83` |
| M-S1 | HMAC-pepper API-key hashing with dual-verify transition | M | `core/security.py:14-16`, `core/config.py`, `services/authentication.py` |
| M-S2+M-S3 | Login throttling + dummy verify + uniform errors + `EmailStr` + `asyncio.to_thread` PBKDF2 with stored iteration count (raise for new hashes) | M | `api/auth.py`, `core/security.py:25-38` |
| M-S4 | Vetted JWT library, `JWT_SECRET` (B2), claim validation → 401 not 500, revocation/logout story; decide JWT's actual role vs API keys | M | `core/security.py:41-89`, `api/auth.py:97-113` |
| M-S5 | Trace previews from sanitised request; single shared redactor (+`tomato_sk_` pattern) | S | `api/gateway.py:61`, `services/observability_service.py:18-35`, `services/guardrails_service.py` |
| M-S6 | Payload caps (`max_length`/`max_items`) + body-size middleware | S | `schemas/chat.py`, `schemas/prompt.py`, `schemas/eval_runner.py`, `main.py` |
| M-S8 | INR budget projection; document single-process constraint or move RPM to PG | M | `services/governance_service.py:58-87` |
| M-T2 | Shared `tests/conftest.py` (mock-pinning before import, scratch DB); migration-from-empty test (`alembic upgrade head` on empty DB → seed → API smoke) wired into CI **without** the `-k not` exclusion; auth test file (signup/login/me/expiry/tamper/duplicates); CI adds mypy + `audit.py` + frontend `tsc`/build job | L | `backend/tests/conftest.py` (new), `.github/workflows/ci.yml`, `frontend/package.json` |
| Repo hygiene | `.gitignore` += `node_modules/`, `dist/`, `.mypy_cache/`, `.ruff_cache/`; `git rm -r --cached frontend/dist frontend/node_modules`; delete dead code (m-C3: Mistral, Lookup, `_check_blocked_topics`) in the same cleanup commit | S | `.gitignore`, git index, `providers/mistral.py`, `models/lookup.py`, `services/gateway_service.py:58-68` |
| Deploy artefacts | Dockerfile(s) + compose (api + postgres; worker documented as in-process), prod env template (`DEBUG=false`, `JWT_SECRET`, eval off), CORS origins per-env, docs/openapi off in prod (m-S3) | M | repo root (new), `main.py:38-51`, `.env.example` |

### P2 — polish / Phase 6

| # | Fix | Effort | Files |
|---|---|---|---|
| M-C3 | Split `App.tsx` by screen + `useApi` hook/auth context (977 lines → per-screen modules) | L | `frontend/src/App.tsx`, new `screens/`+`hooks/` |
| UX §6 | Streaming + tools + chaos controls in playground; eval dataset builder + run history + comparison table; observability spend card + trace empty state; fix 3D "fast/strong" copy | L | `frontend/src/App.tsx` screens (post M-C3), `components/GatewayTopology3D.tsx:48` |
| m-C1/m-C5/m-C6 | Remove log-and-raise (EX005), governance-skip warnings, repository read translation | S | `services/authentication.py`, `services/team_service.py`, `services/governance_service.py`, `repositories/team_repository.py` |
| m-C2 | Cache cap, limiter eviction, SQL aggregates for dashboard | M | `services/semantic_cache.py`, `services/governance_service.py`, `services/observability_service.py:177-219` |
| m-C4 | `ChatContext` dataclass; move trace emission into service | M | `services/gateway_service.py`, `api/gateway.py` |
| m-C8/m-C9/m-C10 | Per-action pending state, fetch timeouts, `encodeURIComponent`, modal Esc/focus, keyboard-accessible rows, 3D effect-dep fix, clipboard catch, `@types/three` → devDeps, add ESLint + `lint` script | M | `frontend/src/*`, `package.json` |
| m-S1/m-S2/m-S4/m-S5 | Request-ID allowlist regex; central `HTTPException` shape; `DEBUG` prod guard; signup name-suffix + IntegrityError translation | S | `main.py:60`, `main.py` handlers, `core/config.py`, `api/auth.py` |
| Phase 6 docs | Root `README.md` (architecture, setup incl. frontend, env table incl. new secrets, API examples, mock-vs-real, quota design, test commands, perf results, deploy URL); record load-test results from `scripts/load_test_streaming.py` (add `__main__` + gateway-overhead split); screenshots/demo script; 20-min walkthrough; refresh stale `frontend/README.md` + `docs/releases/known-issues.md` | M | repo root (new), `backend/scripts/load_test_streaming.py`, `docs/` |

---

## 9. Appendix

### Files reviewed (this audit, current tree as of `git status` at audit time)

Backend: `app/main.py`, `app/core/{config,security,exceptions,logging}.py`, `app/api/{auth,gateway,health,evaluation,eval_runner,observability,prompts,refund_agent}.py`, `app/services/{authentication,team_service,gateway_service,routing_service,resilience,quota_service,governance_service,guardrails_service,semantic_cache,observability_service,prompt_service,eval_runner_service,refund_agent_service,refund_tools}.py`, `app/repositories/team_repository.py`, `app/providers/{base,mock,gemini,groq,mistral,factory}.py`, `app/models/{__init__,user,team,api_key,usage_record,real_provider_quota,trace,prompt,evaluation,refund,lookup}.py`, `app/schemas/{chat,prompt,evaluation,eval_runner}.py`, `app/db/{session,base}.py` (base via imports), `alembic/versions/{a5ced5b55722,56bf736c9b39}` + chain grep over all 6 migrations, `pyproject.toml`, `requirements.txt`, `.env.example`, `scripts/load_test_streaming.py`, all 6 test files (grep + fixture reads), `.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `.gitignore` (root; no nested gitignores exist).

Frontend: `src/App.tsx` (977 lines, full read), `src/api.ts`, `src/types.ts`, `src/components/UI.tsx`, `src/components/GatewayTopology3D.tsx`, `src/main.tsx`, `src/index.css` (head + grep), `vite.config.ts`, `index.html`, `tsconfig.json`, `package.json`, `README.md`; `dist/` inventoried + secret-grep only (built artefacts not line-reviewed).

Docs/config: `docs/tomato_ai_platform_phase_wise_plan.md` (full, 832 lines), `docs/development/{setup,configuration}.md`, `docs/deployment/deployment-process.md`, `docs/releases/known-issues.md`, prior reviews in `docs/reviews/` used as re-verification checklists only.

### Methods

Read/grep evidence for every claim (file:line inline). Grep sweeps: secrets patterns, `print(`/bare-except/`os.environ`/`eval`/`shell=True` (clean), `dangerouslySetInnerHTML`/`innerHTML`/`localStorage`/`href=`/`src={` (frontend sinks), `HTTPException`, `timeout`, `Any`, route inventory (23 routes), test inventory (47 tests, names grepped). Tooling: ruff (both scopes), system mypy, skill `audit.py`, mock-pinned pytest — exact commands/results in §7. **No real provider calls; `backend/.env` was never read; no secrets printed (fake test strings only, and those are the repo's own fixtures).**

### Unverifiable / not reviewed (explicit, never silently omitted)

- Live deployment state (only the parent session's 2026-12-27 browser simulation was available; this audit made no live HTTP calls). Whether the running dev backend has `EVAL_ENDPOINTS_ENABLED` on, what its DB quota count is, and whether its schema reached head via Alembic are all **unverified here**.
- Frontend build/typecheck of current sources (npm/tsc shell-denied, §7); dependency vulnerability status (`npm audit`/`pip-audit` not run — no network actions taken).
- Exact clock time and current git branch name (shell-denied; date-level timestamp used). Exact tracked-file counts under `frontend/dist`/`node_modules` (tracked *status* proven via `git status` M/D entries; counts not obtained).
- Visual/UX quality beyond code (contrast, layout, 3D rendering) — code-read only.
- `docs/technical-design/*`, `docs/requirements/*`, `docs/architecture/*` deep-read (spot-checked via grep for walkthrough/demo artefacts; none found). `Problem_statement.md` not re-read in full (plan §7 is the operative checklist per AGENTS.md).

### Working-tree state at audit time (for whoever picks this up)

HEAD `6a0bff0`. Uncommitted: modified `backend/app/api/refund_agent.py`, `core/security.py`, `main.py`, `models/__init__.py`, `frontend/src/{App.tsx,types.ts,index.css}`, `frontend/src/components/GatewayTopology3D.tsx`; **untracked** `backend/app/api/auth.py`, `backend/app/models/user.py`, `backend/alembic/versions/a5ced5b55722_add_users_table.py` (the entire new auth layer is not yet committed — and fails ruff, M-T1); tracked-modified `frontend/dist` + `frontend/node_modules` churn (§5). Note: this audit's mock-pinned pytest run recreated the local dev DB schema empty via test fixtures (§7, M-T2 warning) — demo data may need re-seeding.

### Timestamped addendum

- 2026-12-27 (+05:30, date-level): initial full-application audit written. No code was modified by this audit except this report file. Tooling runs: ruff FAIL (3 E501 `.` / 2 E501 CI scope), mypy (system) PASS 52 files, `audit.py` 26 minors, pytest (mock-pinned) 47 passed. Frontend build not run (shell denied).

---

*End of report — `docs/reviews/code-review-2026-12-27-full-application-audit.md`*
