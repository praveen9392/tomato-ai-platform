# Tomato AI Platform — Problem-Statement Compliance Re-Review (follow-up)

> Last updated: 2026-12-27 (+05:30, date-level — `Get-Date` was shell-permission-denied in this session)

> Baseline: `docs/reviews/code-review-2026-12-27-problem-statement-compliance.md` (the compliance report; §9 P0 list re-read and used as the checklist below).
> Branch state: `.git/HEAD:1` = `feat/phase-5-6-ui-e2e-verification`; local refs recomputed by file read — feature `6a0bff0837a521a70ff0f14b80983e554fa1c75f` (`.git/refs/heads/feat/phase-5-6-ui-e2e-verification:1`), `main` `6d3ecd3fb4202ee18791d1f7e9ee18801c7e2335` (`.git/refs/heads/main:1`) — **identical hashes to the compliance scan**, i.e. today's new/changed files are uncommitted working-tree state (nothing new is on either branch yet). Remote: `https://github.com/praveen9392/tomato-ai-platform.git` (`.git/config:9`, unchanged).
> Mock-mode audit only; 0 real provider calls; `.env` values never read/printed (env var *names* and committed placeholder values only). Shell permission-denied in this session — every "not run" below is stated, never estimated as executed.

**Main-agent quick scan — independently confirmed/refuted:** root `README.md` (41 lines) and `ARCHITECTURE.md` (23 lines) **do now exist** ✅; `render.yaml` (22 lines) **does exist** ✅; no `Dockerfile`/`docker-compose` (glob clean) ✅; `config.py:21` is still `REAL_PROVIDER_CALL_LIMIT = Field(10, ge=0, le=10)` ✅ confirmed; `config.py:31` still defaults `JWT_SECRET` to `"dev-jwt-secret-change-me-in-production"` ✅ confirmed. New since compliance scan: `frontend/vercel.json`, Vite `/api` proxy, Alembic revision `8d0ed184a0cf` (empty — §2 item 4). **Not changed despite "many modified files":** `gateway.py`, `gateway_service.py` envelope, `eval_runner_service.py`, `refund_agent_service.py`, `security.py`, `team_repository.py`, `observability_service.py` redactor, `providers/{gemini,groq}.py` parse-wrap — all read line-identical to the compliance scan.

---

## 1. Submission verdict (updated)

### Verdict: **NOT READY to submit yet — but now one short, well-defined P0 pass away**

Progress is real but narrow: docs/deployment *artefacts* now exist (README/ARCHITECTURE/render.yaml/vercel.json, Vite `/api` proxy), which fixes the "nothing to deploy from" blocker structurally. However the new `render.yaml` as written would deploy the backend in **real mode with a 10-call cap and the eval hooks disabled** (`render.yaml:13-18`, and no `EVAL_ENDPOINTS_ENABLED` anywhere in the file) — deployed verbatim, that is *worse* for grading than not deploying (chaos-on requests fail in real mode, gateway turns 503s if provider keys are blank, hooks 404). The composite-PK migration added today is an **empty stub** (`upgrade(): pass`), so from-empty databases still get the old global PK. And none of today's files are committed/merged yet (branch hashes unchanged).

### Revised score estimate (vs 59/100 baseline)

Basis: code-as-read today, deployed in a *correct* mock configuration (i.e. after the §8 render.yaml env fixes). Per-area deltas vs compliance §2; unchanged areas one-line.

| Area | Baseline → Revised | Delta reason |
|---|---|---|
| Gateway (15) | 10 → **10** | Unchanged (streaming tools, error shape untouched) |
| Routing (15) | 11 → **11** | Unchanged (cheapest≡fastest; no policy setter) |
| Budgets (10) | 6 → **6** | Unchanged (INR unprojected) |
| Cache (8) | 5 → **5** | Unchanged (lexical embeddings, global counters) |
| Guardrails (12) | 8 → **8** | Unchanged (trace-preview leak remains) |
| Prompt/evals (12) | 6 → **6** | Unchanged (no render path, sync runs, no real-refusal) |
| Observability (10) | 5 → **5** | Unchanged (fabricated fields, no stream traces) |
| Agent (8) | 5 → **5** | Empty migration adds no deployed-schema fix |
| Engineering (10) | 3 → **5** | +2: README/ARCHITECTURE/render.yaml/vercel.json now exist and scoring rubrics reward deployment artefacts + docs presence — held at 5, not higher, because README is 41 lines missing most required bullets (§5), render.yaml env values are wrong (§4), load numbers still absent, migration stub empty |
| **Core total** | 59 → **61/100** | Range ≈57–64 |
| Bonus (+30) | 0 → **0** | Still no MCP/A-B-online/Hindi/shadow |

**As-is hazard:** if `render.yaml` is applied verbatim (`LLM_MODE=real`, `ALLOW_REAL_PROVIDER_CALLS=true`, limit `10`, no eval flag), expect the live deployment to score drastically lower (~25–35): with provider keys blank every chat 503s (`gemini.py:48-56`/`groq.py:43-51` guards); with keys set, chaos fallback fails in real mode (`gateway_service.py:205-206,230-234` re-raise) and evaluator calls burn unneeded real quota under a doubled cap. Fixing three env values in render.yaml (XS, §8 item 1) removes this cliff entirely.

---

## 2. P0 disposition table (compliance §9 item-by-item)

| # | Compliance P0 item | Disposition | Fresh evidence (file:line) | Remaining gap (smallest fix) |
|---|---|---|---|---|
| 1 | Cap `Field(3, ge=0, le=3)` | ❌ **Still open (code); worsened in deploy config** | `config.py:21` unchanged `Field(10, ge=0, le=10)`; `.env.example:10` still `=3` (example-only protection); **`render.yaml:17-18` sets `REAL_PROVIDER_CALL_LIMIT = "10"`** | Honest judging: the *external* `Problem_statement.md` contains **no cap wording at all** (grep `quota\|cap`: only RPM/token limits at `:226-229`) — cap-3 is an *internal-plan* rule (`docs/tomato_ai_platform_phase_wise_plan.md:115,544,811`). So limit 10 doesn't violate the external brief text, but it (a) contradicts the internal plan + `docs/development/configuration.md:6` ("bounded 0..3"), (b) breaks the repo's own guard test (`test_security_and_health.py:28-32` expects `5` rejected — statically still fails), and (c) in render.yaml is paired with real mode (see §4). Fix: `config.py:21` → `Field(3, ge=0, le=3)` (XS) **and** render.yaml value `"3"` |
| 2 | Delete `backend/test.py` | ❌ Still open | File still exists (glob `backend/test.py` hits; content unchanged stray SDK script from compliance scan) | `git rm` / delete file (XS) |
| 3 | `.env.example`: +JWT_SECRET/cache, `DEBUG=false` | ❌ Still open | `.env.example:1-20` byte-identical: `DEBUG=true` (`:3`), no `JWT_SECRET`, no `SEMANTIC_CACHE_*` lines | Append 3 lines, flip DEBUG (XS) |
| 4 | JWT secret required, no default; CI env | ❌ **Still open in code; mitigated on Render only** | `config.py:31` default unchanged; no validator; CI env (`ci.yml:31-35`) has no `JWT_SECRET`. **But** `render.yaml:11-12` `JWT_SECRET: generateValue: true` — Render will generate and inject a real secret on that deployment (not plaintext in repo ✅; grep of render.yaml for secret patterns clean). `security.py:50-52` still `_jwt_secret()` → settings only, no `DATABASE_URL` fallback ✅ (prior fix intact) | Code: drop default, add startup guard, add `JWT_SECRET: test-…` to CI env + test `Settings()` calls (S). Render deployment alone is safe on this axis; any other host copying `.env.example` is not |
| 5 | Eval + agent mock-locks (422 before any call); eval always mock providers | ❌ **Still open (both)** | `eval_runner_service.py:126` still `ProviderFactory.create_all()`; no `LLM_MODE` guard anywhere in `run_evaluation` (`:95-172`); docstring `:106` still claims mock protection it doesn't implement. `refund_agent_service.py:11-55` unchanged: no guard, `model="auto"` (`:28`) routes via gateway → in real mode reserves/spends quota (`gateway_service.py:99-112`). No new tests (47 total, unchanged §7) | Add entry guard `if settings.LLM_MODE != "mock": raise ValidationError(…)` (422, `exceptions.py:75-81`) in both services; eval: construct two explicit `MockProvider(name="gemini"/"groq", …)` (mirror `factory.py:15-26`) instead of `create_all()` (S) |
| 6 | Composite-PK migration (new revision) + from-empty proof + two-team seed test | ⚠️ **Stub added — schema NOT fixed** | New revision `8d0ed184a0cf_mock_orders_composite_pk.py` exists, `down_revision='f170e24fd09b'` (`:16`) — chain stays linear, single head ✅. **But `upgrade()`/`downgrade()` are autogenerated `pass` stubs (`:21-32`)**: from-empty `alembic upgrade head` still creates `mock_orders` PK `order_id` only (`56bf…:124`). No scratch-DB/alembic test exists (grep tests: only the excluded real-repo test mentions alembic by name, `test_security_and_health.py:240`); fixtures still `drop_all/create_all` (`test_phase4.py:22-24`, dev-DB wipe hazard unchanged); no two-team seed test (grep: none) | Fill `8d0ed184a0cf` upgrade/downgrade with real PK/FK alteration (drop old PK/FK, add composite) — **caution:** if any live DB (Neon) already ran `upgrade head` stamping `8d0ed` with the empty body, filling it retroactively won't re-run there; check `alembic current` on that DB and add a *new* revision instead if stamped. Then run upgrade-from-empty once + two-team seed test (S–M) |
| 7 | Delete/fix `createDemoTeam`; Vite `/api` proxy | ⚠️ **Proxy fixed; dead function remains** | `vite.config.ts:10` now `"/api": "http://127.0.0.1:8000"` ✅. `createDemoTeam` still defined at `App.tsx:170-191` posting `/v1/eval/teams` (`:173`) with wrong fields; grep shows the name only at its definition — still uncalled dead code (UI buttons go to Keys tab) | Delete the function (XS). Production path is Vercel rewrites anyway (`vercel.json:7-10` includes `/api`) |
| 8 | Enforce key `expires_at` (or drop UI claim) | ❌ Still open | `team_repository.py:22` still filters only `is_active.is_(True)`; no expiry predicate; no expired-key test (grep tests: `expires_at` hits are refund-window/cache only). README now *advertises* it: `README.md:6` "scoped Bearer API keys with configurable expiration" — claim still unbacked | Add expiry predicate to `get_active_team_by_key_hash` + 401 test, or soften README/UI copy (S/XS) |
| 9 | Trace envelope + stream traces + unified preview redaction | ❌ **Still open (all three)** | `gateway_service.py:159` return type still plain `ChatCompletionResponse`; `api/gateway.py:91-113` still substring-inferred provider + `getattr` defaults + `retry_count=0`; stream branch `:39-60` still emits no trace; agent `:68-87` still inferred/`getattr`. Preview still original payload (`api/gateway.py:61`) through weaker patterns (`observability_service.py:18-35`: PAN `[A-Z]` only `:23`, phone `[6-9]\d{9}` only `:22`, no `tomato_sk_`) — lowercase PAN / spaced phone still leak into trace previews; no new observability tests (47 unchanged) | Envelope + stream emit + reuse `guardrails_service.redact_pii` for previews (M) |
| 10 | Root README + ARCHITECTURE (full checklist) | ⚠️ **Existence fixed; contents thin** | `README.md:1-41`, `ARCHITECTURE.md:1-23` — full bullet audit in §5 | Content pass (S–M, §5 list) |
| 11 | Deploy + same-origin (± CORS) | ⚠️ **Artefacts exist; values wrong** | `render.yaml:1-22` + `frontend/vercel.json:1-16` rewrites `/v1`,`/api`,`/health` → `tomato-ai-backend.onrender.com` (host matches render service `name` `:3`) — same-origin browser strategy solved *if* Vercel+Render are both deployed. But render env = real/allow/10, no eval flag (§4) | Fix render env values (XS) + manual steps §4/§8 |
| 12 | Load numbers in README | ❌ Still open | Script unchanged (`backend/scripts/load_test_streaming.py:1-48`, still no `__main__`, no overhead/provider split, measures full ASGI incl. mock); README has no numbers section (grep `p95\|load` in README: none); no load test in `backend/tests/` (grep clean) | Run once in mock mode, paste table (S) |
| 13 | Commit + merge to `main`, push, verify Public/default | ❌ Still open | Branch ref hashes identical to compliance scan (header) — today's files uncommitted; `main` ≠ feature | Commit all, merge/ff to `main`, push, verify on GitHub (S) |
| 14 | Gitignore dist/node_modules; history secret scan | ❌ Still open / unverifiable | `.gitignore:1-28` unchanged (no `dist/`/`node_modules/` entries); `frontend/dist/` still on disk (same 3 hashed files); tracked status unverifiable (shell denied — §6 commands); worktree grep of new files clean (render.yaml has no secret values; `JWT_SECRET` is `generateValue` ✅) | Gitignore + `git rm -r --cached` if tracked; run §6 history command (S) |
| 15 | Final live curls | ❓ Not verifiable here | No live URL in README (only `neon.tech` mention `README.md:39` and the onrender hostname inside `vercel.json:5,9,13` — that hostname is a *target*, not evidence of deployment) | User curls in §9 appendix after deploying |

---

## 3. Contract spot-recheck (only where status changed)

- **Eval hooks (`/api/eval/team`, `/api/eval/providers`): code unchanged ✅, deployment implication regressed.** Code still exact (`api/evaluation.py:31-48`, `schemas/evaluation.py:7-15`, applied via `team_service.py:22-29`). But `render.yaml` never sets `EVAL_ENDPOINTS_ENABLED` → defaults `False` (`config.py:29`) → both hooks **404 on the Render deployment as configured**. This is now the single most likely automated-test failure on the live link. One env line fixes it.
- **Chaos + `model:"auto"`: code unchanged; deployment mode flips the verdict.** In mock mode chaos-on success + policy routing behave as in compliance §3 C6/C10. Under render.yaml's `LLM_MODE=real`, chaos path re-raises without fallback (`gateway_service.py:205-206` non-stream; `:230-234` stream) and blank provider keys → 503s. Contract status is therefore **deployment-gated, not code-gated**, today.
- **Vite dev proxy:** `/api` added (`vite.config.ts:10`) — dev-mode browser calls to eval hooks now reach the backend. Production equivalent is the Vercel rewrite set (`vercel.json:2-15`), which covers `/api` ✅ (the compliance report's missing-proxy concern is closed for both dev and Vercel-prod paths).
- Everything else (Bearer parsing incl. case-sensitive scheme and unenforced key expiry, flat error envelope, second-tool/streaming-tool gaps, cheapest≡fastest) is unchanged from compliance §3 — not re-tabled here.

---

## 4. Deployment assessment (`render.yaml` line-by-line + `vercel.json`)

Verdict up front: **structure is right, values are wrong.** The two-host topology (Render web service + Vercel static with rewrites + Neon Postgres) is a coherent answer to the same-origin problem — *if* the three env values are corrected and the manual steps below are done. As committed, do not apply it.

| `render.yaml` element | Verdict | Detail |
|---|---|---|
| `type: web, name: tomato-ai-backend, runtime: python` (`:2-4`) | ✅ | Name matches the hardcoded rewrite target host in `vercel.json:5,9,13` (`tomato-ai-backend.onrender.com`) — consistent pair; if the Render service ends up with a suffixed name, rewrites break (verify actual `.onrender.com` hostname after first deploy) |
| `rootDir: backend` (`:5`) + `pip install -r requirements.txt` (`:6`) | ✅ | Correct for repo layout (`backend/requirements.txt` exists, all-`>=` pins — reproducible enough for a demo deploy) |
| `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` (`:7`) | ✅ with warning | Cwd = `backend/` so `app.main` + `alembic.ini` resolve correctly. Warning: this runs the **empty** `8d0ed…` migration — harmless, but the deployed schema keeps the global `mock_orders` PK (§2 item 6) |
| `DATABASE_URL sync:false` (`:9-10`) | ⚠️ Manual step | Blueprint will prompt for the value (not in repo ✅). **Format trap:** must be `postgresql+asyncpg://…` (`db/session.py:11-13` builds an async engine directly from the string); Neon's default `postgresql://…` string will fail SQLAlchemy async dialects. README:39 shows the `+asyncpg` form — copy that shape |
| `JWT_SECRET generateValue: true` (`:11-12`) | ✅ | Render generates a persistent secret; **no plaintext secret in repo** (grep clean). This mitigates the code-default flaw *on this host only* |
| `LLM_MODE: real` (`:13-14`) | 🔴 **Blocker** | Must be `mock` for submission grading (chaos semantics, 503-on-blank-keys, quota burn — §3). Change value to `mock` |
| `ALLOW_REAL_PROVIDER_CALLS: "true"` (`:15-16`) | 🔴 **Blocker** | Must be `"false"` (paired with mock; also makes any accidental real-mode flip fail settings validation `config.py:38-39`) |
| `REAL_PROVIDER_CALL_LIMIT: "10"` (`:17-18`) | 🔴 Wrong | Must be `"3"` for the internal cap (external brief is silent on a cap — §2 item 1 — but 10 contradicts the plan/docs/tests and only matters in real mode; set `3` anyway) |
| `GROQ_API_KEY` / `GEMINI_API_KEY sync:false` (`:19-22`) | ⚠️ Unnecessary in mock | Remove, or leave blank at blueprint prompt. Leaving prompts invites pasting keys that make the real-mode misconfiguration live |
| *(missing)* `EVAL_ENDPOINTS_ENABLED` | 🔴 **Blocker** | Absent → `False` (`config.py:29`) → evaluator hooks 404 live. Add `value: "true"` (+ document the open-minting trade-off in README, §5) |
| *(missing)* `healthCheckPath`, `plan`, `region` | ⚠️ | No `healthCheckPath: /health/ready` → Render relies on port-scan deploy checks; add it (endpoint exists `api/health.py:23-31`). No `plan:` → free instance: **spins down when idle** — evaluator's first hit pays a cold start (and Vercel rewrite proxying to a sleeping Render service may time out before it wakes). "Stays up to 31 Jan" on free tier = technically deployed, practically asleep — accept explicitly or use a paid/always-on plan and say so in README |
| *(absent)* frontend service in render.yaml | ✅ by design | Frontend is Vercel (README:41): manual Vercel import of the repo with root `frontend/`; `vercel.json` rewrites do the same-origin proxying (`/v1`,`/api`,`/health` → onrender host `:2-15`) — browser relative fetches (`api.ts:24`) then hit Vercel, which forwards server-side, so backend CORS (`main.py:47` localhost-only) never sees the browser origin for those paths. Direct-to-onrender evaluator calls bypass Vercel/CORS entirely (server-to-server). Works — provided the onrender hostname in `vercel.json` is exactly the deployed service's |
| *(absent)* Render Postgres service | ⚠️ by design | README:39 uses Neon instead — manual provisioning step (create Neon DB → copy `+asyncpg` URL into Render `DATABASE_URL`) |

**Exact remaining manual deploy steps (after §8 XS env fixes):** ① create Neon Postgres, note `postgresql+asyncpg://` URL; ② apply render.yaml blueprint (or create web service with same build/start), supply `DATABASE_URL` (and nothing else sensitive in mock mode); ③ import repo in Vercel with root `frontend/` (confirm build = `npm run build` per `package.json:8`, output `dist`); ④ verify the actual backend hostname equals `tomato-ai-backend.onrender.com` or edit `vercel.json:5,9,13`; ⑤ curl checklist in appendix §9; ⑥ keep-warm consideration for free-tier sleep (paid plan or uptime ping — state choice in README). No code change is needed for CORS under this topology.

---

## 5. README / ARCHITECTURE checklist

### `README.md` (41 lines) — present vs required

| Required bullet | Status | Evidence / gap |
|---|---|---|
| Setup commands (backend + frontend) | ⚠️ Partial | Backend venv/alembic/uvicorn ✅ (`README.md:15-23`), frontend `npm install`/`npm run dev` ✅ (`:24-29`). Missing: copy `.env.example`→`.env` + `DATABASE_URL` step — as written, `alembic upgrade head` at `:21` fails with no `DATABASE_URL` configured. Windows venv path shown; mac/linux activation differs (acceptable, note) |
| Env var table (all `config.py` fields) | ❌ Missing | Grep: no `JWT_SECRET`, `EVAL_ENDPOINTS_ENABLED`, `SEMANTIC_CACHE_*`, `DEBUG` in README. Deployment flags (`LLM_MODE=mock`, `ALLOW_REAL_PROVIDER_CALLS=false`) never stated — and render.yaml currently says the opposite (§4) |
| Test logins / demo-team flow (incognito) | ❌ Missing | No credential/flow section. The working flow exists in code (sign-up auto-provisions key `api/auth.py:50-80` → `App.tsx:131-133`; returning users via Keys tab `App.tsx:946-968`) but README never tells an evaluator to do it; dead sandbox function still in code (§2 item 7) |
| Feature status M1–M8 (honest) | ❌ Missing as status table | Feature bullets exist (`README.md:5-12`) but read as all-done marketing; two claims are currently unbacked: key "configurable expiration" (`:6`, unenforced §2 item 8) and eval "side-by-side A/B" without the sync/no-render caveats. No per-M status/limitations |
| Load-test numbers (50 streams, overhead p95) | ❌ Missing | No results anywhere; script unchanged, no `__main__` (`load_test_streaming.py:28-48`) |
| Test commands/results | ⚠️ Commands only | `pytest tests -q` + `ruff check app tests` ✅ (`README.md:31-36`); no mypy/frontend build mention, no results/pass counts (and none could be honestly pasted this session — §7) |
| API examples (chat/auto/chaos/stream/tools, eval hooks) | ❌ Missing | Endpoints named in bullets only; no curl/OpenAI-SDK example, no chaos header example |
| Quota design | ❌ Missing | Not mentioned (ARCHITECTURE has one line, below) |
| AI-usage log / honesty note | ❌ Missing | Brief checklist wants it; absent |
| Live/deploy URL | ❌ Missing | Deployment listed as stack names only (`README.md:38-41`: Neon/Render/Vercel) — no URL to click. `vercel.json` implies intended hosts but nothing states they're live |
| Eval-flag trade-off | ❌ Missing | `EVAL_ENDPOINTS_ENABLED=true` requirement + open team-minting consequence nowhere documented |

### `ARCHITECTURE.md` (23 lines)

| Required bullet | Status | Evidence / gap |
|---|---|---|
| Diagram | ⚠️ Present (ASCII) | Text tree `ARCHITECTURE.md:4-17` — renders anywhere, honestly shows single-process topology incl. in-process queue worker (`:16`). No mermaid/image (acceptable; ASCII is fine and cannot break) |
| Data model | ⚠️ Names only | Table list at `:15`; no columns/FKs/keys. **Line 22's composite-PK claim is currently inaccurate as deployed-from-migrations** (empty migration §2 item 6) — fix migration or soften claim |
| Trade-offs | ⚠️ 4 bullets | Provider isolation, async observability, composite keys, quota `FOR UPDATE` (`:19-23`) ✅-ish. Missing: in-memory state/RPM/cache limits, lexical embeddings, sync evals, buffered real streaming |
| Walkthrough topics (hot-path end, breaker, cache wrong-answer, tenant isolation, quota, 10× bottleneck) | ❌ Not answered | Tenant isolation named (`:9`), quota one-liner (`:23`); hot-path boundary (usage commit is sync, trace is async), breaker thresholds/recovery, cache guards, and bottleneck analysis are absent — §7 of compliance report has ready-made answers to paste |

Net: existence problem solved; content is a solid *stub*. The §8 README pass is mostly writing, ~30–45 min, no code.

---

## 6. Hygiene (branches / secrets / tracked junk)

- **Branches:** function refs unchanged (§ header) — feature `6a0bff0…` ≠ `main` `6d3ecd3…`; with hashes identical to the compliance scan, **today's files (README/render/vercel/migration/proxy) are not yet in any commit** visible via refs. Merging is still entirely ahead of the user: commit → merge/push feature → fast-forward `main` → verify GitHub default branch contains `README.md`/`render.yaml`. Ahead/behind counts unverifiable (shell denied).
- **`.gitignore`:** unchanged (`:1-28` — still no `dist/`, `node_modules/`, cache dirs). `frontend/dist/` present on disk with the same hashed filenames as the compliance scan (`index-D4WPKhrQ.js` etc., glob). Tracked-or-not **unverifiable** this session. User commands: `git ls-files frontend/dist frontend/node_modules | Measure-Object -Line`; if >0: add ignores + `git rm -r --cached frontend/dist frontend/node_modules`.
- **Secrets, worktree (grep, masked reporting):** patterns `sk-…{16,}`, `ghp_…`, `AKIA…`, `BEGIN…PRIVATE KEY`, `gsk_…` over `render.yaml` — clean (JWT is `generateValue`, provider keys `sync:false`, no values). Prior clean results for `backend/app`/`frontend/src` stand (code unchanged in those trees); only known hits remain the fake test fixture (`tests/test_phase4.py:181`, masked `sk-1234…`) and the brief's placeholder (`docs/Problem_statement.md:132`). `.env` tracked? **Unverifiable** (`git ls-files | grep env` needs shell; `.gitignore:8-10` covers it if untracked — verify with the ls-files command above scoped to `.env`).
- **Secrets, history:** **not run** (shell denied). Timeboxed user command (from compliance §10, still the one to run before pushing public): `git log --all -p -G "(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[A-Z0-9]{12,}|BEGIN [A-Z ]*PRIVATE KEY|tomato_sk_[A-Za-z0-9_-]{16,})" --format="COMMIT %h" | Select-String "COMMIT|tomato_sk_|sk-|ghp_|AKIA|PRIVATE" | Select-Object -First 50`
- **Strays:** `backend/test.py` still present (§2 item 2). `frontend/README.md` staleness from compliance scan not re-checked/fixed in the new root README pass (root README now exists, so impact is minor).

## 7. Tooling exact (this session)

**Executed: nothing.** First probe (`Get-Date …; git branch/status/log`) returned `Permission denied: shell`; audit proceeded by file reads only. Never claim results not run:

| Command | Result |
|---|---|
| `Get-Date` | Not run — shell denied → date-level `2026-12-27 (+05:30)` used |
| `git status/log/ls-files` (branch, ahead/behind, tracked junk, `.env` tracked) | Not run — shell denied; refs read from `.git/refs/heads/*` files instead (§6) |
| `backend/.venv\Scripts\pytest -q` (venv authoritative) | Not run — shell denied. Test inventory unchanged: **47** `def test_` (grep) — security 10, phase3 21, gateway 4, providers 5, phase4 5, health 2. Static predictions unchanged from compliance §8: settings-cap test (`test_security_and_health.py:28-32` vs `config.py:21` le=10) and eval-refusal test (`test_phase4.py:158-170` vs no guard) should still fail — **predictions, not executions** |
| `ruff check .` / `ruff check app tests` | Not run — shell denied. CI form is `ruff check app tests` (`ci.yml:52`) |
| `mypy app` | Not run — shell denied; no CI step (`ci.yml:51-55`), venv-vs-system mypy presence unverifiable here |
| `python .agents/skills/clean-production-python/scripts/audit.py backend/app backend/tests` | Not run — shell denied |
| `npm run build` / lint | Not run — shell denied. Build script exists (`package.json:8` `tsc && vite build`); **no lint script** (`:6-10`). `dist/` filenames unchanged since compliance scan suggests no rebuild happened today (weak evidence, labelled as such) |
| `alembic upgrade head` (empty DB) / load test | Not run — shell denied; load script still has no `__main__` (`load_test_streaming.py:28-48`) so it cannot be run as-is without a wrapper |

**Regressions/new findings in today's modified files (static):** ① `render.yaml` real-mode+limit-10 env (Blocker, §4) — new today. ② Empty migration `8d0ed184a0cf:21-32` + `ARCHITECTURE.md:22` composite claim — docs now assert a schema the migrations don't produce (Major, honesty). ③ `vercel.json:5,9,13` hardcodes `tomato-ai-backend.onrender.com` — correct only while the Render service keeps that exact name. ④ Unchanged-but-rechecked: provider parse still outside try (`gemini.py:145`, `groq.py:137` — `return self._parse_response(...)` after the except block; grep confirms no `except (ValueError…)` wrapper added); `main.py:47` CORS still localhost-only (harmless under Vercel-rewrite topology, §4); `security.py:86` `int(payload.get("exp",0))` ValueError path and PBKDF2 sync hashing unchanged; no new `print`/bare-except/suppression patterns introduced in the new files (README/ARCH/render/vercel/migration are data/docs).

---

## 8. Remaining P0 before 23:59 (ordered, XS first) vs can-submit-anyway risks

### P0 — do these, in this order

1. **XS (≈2 min) — Fix `render.yaml` env values:** `LLM_MODE: mock`, `ALLOW_REAL_PROVIDER_CALLS: "false"`, `REAL_PROVIDER_CALL_LIMIT: "3"`, add `EVAL_ENDPOINTS_ENABLED: "true"`; delete the two provider-key entries (unneeded in mock). *This is the difference between a deployable submission and an actively harmful one.*
2. **XS — `config.py:21`:** `Field(3, ge=0, le=3)`. (Env in item 1 protects the Render deploy; this protects every other way of running + fixes the guard test.)
3. **XS — Delete** `backend/test.py` and dead `createDemoTeam` (`App.tsx:170-191`).
4. **XS — `.env.example`:** append `JWT_SECRET=`, `SEMANTIC_CACHE_THRESHOLD=0.85`, `SEMANTIC_CACHE_TTL_SECONDS=300`; `DEBUG=false`.
5. **S — Fill the composite-PK migration** (check `alembic current` on Neon first — if `8d0ed…` already stamped there, add a *new* revision instead of editing it): real `upgrade`/`downgrade` for PK `(order_id, team_id)` + composite FK on `refund_requests`, matching `models/refund.py:25-28,41-46`. Quick-verify from-empty + two-team seed locally.
6. **S — Mock-locks:** `LLM_MODE != "mock"` → 422 guard at `eval_runner_service.run_evaluation` entry and `refund_agent_service.resolve_refund_case` entry; eval constructs explicit mock providers (not `create_all()`).
7. **S — README content pass:** env table (all `config.py` fields + deployment values from item 1), incognito test-login/demo flow (sign-up → auto key → playground; returning user → Keys tab), eval-flag trade-off note, load-test numbers section (run script via a scratch `asyncio.run(run_load_test(key))` in mock mode — do not commit the key), feature-status/limitations honesty pass (fix `:6` expiration claim or enforce expiry per §2 item 8 — enforcing is one predicate in `team_repository.py:22`), AI-usage note. Paste walkthrough answers (hot-path end incl. sync usage commit, breaker 3/30s, cache guards + lexical caveat, tenant isolation, quota flow, 10× bottleneck: in-process state + pool 10/20 + trace queue 1000) into ARCHITECTURE.md.
8. **S — Git:** commit everything; `.gitignore` += `frontend/dist/`, `frontend/node_modules/`, `.mypy_cache/`, `.ruff_cache/`; `git rm -r --cached` if tracked; run §6 history scan; merge to `main`, push; verify GitHub Public + default branch + creation date; run `pytest -q` (venv) + `ruff check app tests` + `npm run build` on your machine and fix the two predicted failures if items 2/6 slipped.
9. **M — Deploy + verify:** Neon DB → Render blueprint (supply `DATABASE_URL` in `postgresql+asyncpg://` form) → Vercel import (`frontend/`, confirm hostname matches `vercel.json`) → curl checklist (§9). Decide free-tier sleep explicitly (Render free spins down; first-hit cold start through Vercel rewrites is the risk to "stays up to 31 Jan" — paid plan or accept-and-document).

### Can-submit-anyway risks (score loss, not validity)

Trace fabrication/stream-trace gaps, JWT code-default (Render `generateValue` covers the intended deploy), streaming-tool gaps, cheapest≡fastest, INR projection, lexical cache, sync evals, prompt render path, `backend/.venv` tooling unknowns — all remain as scored in §1. None blocks submission once P0 items 1–9 are done; each is a known point deduction with a documented fix path in compliance §9-P1/P2.

---

## 9. Appendix

### Files reviewed this session

New/changed: `README.md`, `ARCHITECTURE.md`, `render.yaml`, `frontend/vercel.json`, `frontend/vite.config.ts`, `backend/alembic/versions/8d0ed184a0cf_mock_orders_composite_pk.py`, `.gitignore`, `.github/workflows/ci.yml`. Re-read unchanged: `backend/app/core/config.py`, `core/security.py`, `api/gateway.py`, `repositories/team_repository.py`, `services/{gateway_service (partial),eval_runner_service,refund_agent_service,observability_service (head)}.py`, `backend/.env.example`, `backend/scripts/load_test_streaming.py`, `frontend/package.json`, `frontend/src/App.tsx` (grep-scoped), branch refs, `docs/Problem_statement.md` (cap grep), `docs/tomato_ai_platform_phase_wise_plan.md` (cap grep). Existence-only: `backend/test.py`, `frontend/dist/*`. Test inventory by grep (47 functions, §7). Not read: `backend/.env` values (never).

### Unverifiable from this session (user must check)

- GitHub Public status, creation date (must be after 21 Dec), default-branch contents, ahead/behind — browser + `git log --oneline main..HEAD` / `HEAD..main`.
- Tracked junk + `.env` tracked + secret history — commands in §6.
- pytest/ruff/mypy/audit.py/`npm run build` results — shell denied (§7); run in venv: `cd backend; .\.venv\Scripts\pytest -q; .\.venv\Scripts\ruff check app tests; .\.venv\Scripts\mypy app` and `cd frontend; npm run build`.
- **Live URL reachability:** no deployed URL is evidenced in-repo (`vercel.json` hosts are targets, not proof). After deploying, run: `curl -s https://<backend-host>/health/ready`, `curl -s https://<frontend-host>/api/eval/providers` (expect `{"providers":["gemini","groq"]}` — this only passes if item 1's eval flag is in), create eval team → chat `{"model":"auto",…}` 200 → `X-Tomato-Chaos: fail-provider=groq` still 200 → `stream:true` ends `data: [DONE]` → tools request returns `tool_calls` → UI incognito sign-up → seed ORD-100 → resolve approved → observability traces visible. Also confirm the Vercel hostname in `vercel.json:5,9,13` matches the real Render hostname (`curl` the onrender host directly).

### Addendum

> Last updated: 2026-12-27 (+05:30, date-level — shell permission-denied; no `Get-Date` available). Re-review written to `docs/reviews/code-review-2026-12-27-problem-statement-compliance-rereview.md` (compliance report untouched). Headline delta since compliance scan: docs/deploy artefacts exist (README/ARCHITECTURE/render/vercel, Vite `/api`), composite-PK migration added but **empty**, and `render.yaml` must be env-corrected (`mock`/`false`/`3`/`EVAL_ENDPOINTS_ENABLED=true`) before any deploy — that XS edit is now the single highest-leverage action before the 23:59 submit.
