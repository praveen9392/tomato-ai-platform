# Mandatory M1–M8 Live Simulation — Re-Check (after fixes)

> Last updated: 2026-12-27 16:17:19 +05:30 (IST)

**Targets:** frontend `http://127.0.0.1:5173/` · backend `http://127.0.0.1:8000/` (uvicorn PID started 2026-12-27 16:14:09, after `.env` edit 14:53:59 and `config.py` edit 16:02:45)
**Baseline:** `code-review-2026-12-27-mandatory-m1-m8-simulation.md` (16:11 IST) and `code-review-2026-12-27-problem-statement-compliance-rereview.md`. Code state: HEAD `6a0bff0` + uncommitted working-tree fixes (13 backend files, ~158+/34−).

## ⚠️ Environment (unchanged, still the top risk)

Local backend process env (from `backend/.env`, names/values of non-secret switches only): `LLM_MODE=real`, `ALLOW_REAL_PROVIDER_CALLS=true`, `REAL_PROVIDER_CALL_LIMIT=10`, `EVAL_ENDPOINTS_ENABLED=true`. Fresh DB ledger: **used 0 / remaining 3** (DB quota row caps at 3 via `min(db, settings)` despite env 10). **No provider-calling probes were executed in this pass** — mode is proven real by process-start time vs `.env` mtime, so chat/stream/eval-run/refund-resolve live tests were intentionally skipped to protect quota. `render.yaml` (deploy config) is correctly fixed to `mock/false/3` + eval enabled (verified last pass).

## Delta vs previous simulation

| Item | Before (16:11) | Now (re-check) | Verdict |
|---|---|---|---|
| Default UI API key | `tomato-dev-key` prefilled → all flows 401 | Redesigned UI: signup gate, key stored only after signup (42-char provisioned), `apiFetch` clears key on 401 with banner message | ✅ Fixed in UI |
| Signup E2E | n/a (old UI) | Fill + submit → **201**, toast “Account created & API key provisioned!”, JWT+key stored, Home+3D topology renders | ✅ Works |
| Config cap | brief/internal cap 3 | Code default `Field(3, ge=0, le=10)` (`config.py:21`); local env still overrides to **10**; fresh-DB ledger effective cap **3** live-verified (remaining 3) | ⚠️ Partial — default fixed, ceiling raised to 10, local env still 10 |
| JWT secret | fallback to `DATABASE_URL` | `settings.JWT_SECRET` used (`security.py:51`), but **known default in source** (`config.py:31`) and **absent from local `.env`** (0 lines) → local process uses the public default. Render generates a real value | ⚠️ Partial — set `JWT_SECRET` in local `.env`; remove code default for prod |
| Eval mock-lock | guard present (HEAD) | **Removed in working tree**: `eval_runner_service.py:126` `ProviderFactory.create_all()`, `mode=settings.LLM_MODE`; test weakened to accept `{201,422,503}` (`test_phase4.py:170`) | ❌ Regressed — in real mode eval runs call real providers |
| Refund agent mock-lock | absent | Still absent; model changed `mock-fast → auto` (`refund_agent_service.py:28`), traced provider inferred from model-name heuristic (`:68-76`) | ❌ Still open (worse in real mode: auto→policy real provider) |
| Trace metadata | provider `"mock"`, cost 0 | Success path: provider inferred from model string (`api/gateway.py:91-96`), cost fallback flat ₹0.05/1K tokens if 0 (`:98-100`). Still `getattr` defaults for cache/fallback, `retry_count=0`; error traces still `provider:"gateway"` (live-verified below); streams still emit no trace | ⚠️ Partial — heuristic, not plumbed envelope |
| Trace redaction | separate narrow patterns | `observability_service.redact_sensitive_text` now runs guardrails `redact_pii` first, then secret patterns (`observability_service.py` diff) | ✅ Mostly fixed (verify lowercase PAN live in mock mode next pass) |
| Refund seed ownership | reassigns foreign order (`team_id = caller`) | Team-scoped SELECT (`api/refund_agent.py:97-107`); model composite PK `(order_id, team_id)` + composite FK (`models/refund.py:25-41`) | ✅ Logic fixed — ⚠️ migration `8d0ed184a0cf` is still an empty `pass` stub, so a from-empty migrated DB keeps the old global PK and second-team seed will 500 there (live DB was `create_all`-built, so live seed works) |
| Groq catalogue | default `llama-3.1-8b-instant` (404 live) | `default_model="openai/gpt-oss-120b"` (`groq.py:26`), added to supported; retired ids still listed | ✅ Default fixed; explicit retired ids still 404 if requested |
| Gemini catalogue | `gemini-2.0-flash` etc. | Added `gemini-4-hydrogen` (`gemini.py:33`); timeout floor raised to 60 s | ⚠️ Unverified upstream (likely invalid id — frontend Playground offers it); retired ids still listed |
| Tests weakened | strict asserts | `test_phase4.py`: eval-refusal `{201,422,503}`, refund provider ∈ {mock,groq,gemini}; `test_security_and_health.py`: cap-invalid value 5→11 | ❌ Regression-masking — restore strict asserts with the code fixes |
| DB state between passes | signup key valid | Previous signup key now **401 Invalid or inactive** — dev DB was reset (`drop_all` fixtures / restart cycle). UI still shows signed-in shell (JWT cosmetic; `apiFetch` clears API key on 401 only on `callApi` paths) | ⚠️ Test-DB churn destroys demo state; use scratch test DB |

## Live provider-free results this pass

| Probe | Result |
|---|---|
| Fresh eval team (`rpm=60, budget_inr=5000, blocked_topics=["bannedword"]`) | 200, 42-char key ✅ |
| Metrics fresh team | `total:0, real_calls_used:0, real_calls_remaining:3` ✅ (effective cap 3 on fresh ledger) |
| Blocked-topic chat (`bannedword`) | **403** `policy_violation`, pre-provider ✅ |
| Metrics immediately after blocked | still total 0 (async trace lag), quota unchanged 0/3 |
| Metrics re-fetched later | `total_requests:1, error_rate:1.0, provider_distribution:{"gateway":1}` — blocked trace persisted async ✅ (provider=`gateway` pollution confirmed) |
| Prompt create v1 / v2 (`refund-summary-md`) | 201 / 201, both inactive ✅ |
| Promote v2 | 200, `active_version:2`; actor taken verbatim from client payload (`"recheck"`) ⚠️ |
| Eval dataset create (2 items) | 201 ✅ (run **not** executed — real-mode provider risk) |
| Refund seed (Team A) | 201 `["ORD-100","ORD-101"]` ✅ |
| Get `ORD-100` | 200 Asha / Organic Tomatoes / ₹180 / delivered / 1d / perishable ✅ |
| Cache metrics (fresh DB) | `{hits:0, misses:0, entries:0}` ✅ |
| Traces list | blocked trace present: `provider:"gateway", model:"auto", status:"error", error_category:"policy_violation", latency_ms:0.039` |

## Per-mandatory delta

- **M1** — unchanged from baseline except Groq default model now served (`gpt-oss-120b`); retired explicit ids still 404; no live chat this pass (real mode). UI signup→key provisioning ✅ (frontend E2E), API key no longer a fake default ✅.
- **M2** — unchanged live: chaos-groq would still 503 in real mode (no chat probes sent). Breaker/retry code unchanged. Catalogue/default-model fixes help auto/explicit-gpt-oss paths only.
- **M3** — effective cap on fresh ledger is 3 ✅; code ceiling raised to 10 and local env still 10 ⚠️. Token budget still not settable via eval hook. No live breach probes (quota protection).
- **M4** — unchanged (metrics endpoint live, fresh counters 0). No live hit/miss sequence this pass.
- **M5** — blocked-topic live ✅ again. Trace redaction unified onto guardrails `redact_pii` ✅ (code-verified). PII/schema live chats skipped (real mode).
- **M6** — prompt lifecycle live ✅ (create×2 inactive → promote v2 active). Eval **run** skipped; runner mock-lock **regressed** in working tree (see Delta).
- **M7** — failure traces emit + persist async ✅ (lag seconds); provider inference heuristic improves success traces but error traces remain `gateway`, streams none, spend still flat-rate fallback. Dashboard UI (previous pass): spend card raw JSON, provider card blank at zero.
- **M8** — seed/get live ✅; seed-steal logic fixed ✅; composite PK in model but **migration stub empty** ⚠️; resolve not executed (real-mode, no mock-lock).

## Remaining must-fix (ordered)

1. **Local `.env` → mock for demos/grading runs:** `LLM_MODE=mock`, `ALLOW_REAL_PROVIDER_CALLS=false`, `REAL_PROVIDER_CALL_LIMIT=3` (render.yaml already correct — local env is the odd one out); restart backend. Then re-run the skipped live probes (PII, schema-repair, RPM/INR breach, cache hit, eval run, refund resolve, chaos-groq success, breaker sequence) safely in mock mode.
2. **Restore eval mock-lock + strict tests:** reinstate `LLM_MODE != "mock" → 422` and explicit `MockProvider` in eval runner; same guard in refund agent (or force mock provider model there); revert weakened asserts (`{201,422,503}`, provider∈set, cap-invalid=11) to strict originals; cap back to `le=3` in code.
3. **Fill migration `8d0ed184a0cf`** (composite PK/FK) — if a deployed DB already stamped it, add a successor revision instead; verify `alembic upgrade head` from empty + two-team seed.
4. **JWT:** set a real `JWT_SECRET` in local `.env`; drop the code default for production profiles.
5. **Trace envelope:** return `(provider, model, latency, cost, cache_hit, fallback_used, retry_count)` from `GatewayService`; emit stream traces; stop hardcoding error provider to `"gateway"`; use per-model cost rates incl. `gpt-oss-120b`.
6. **Catalogue:** remove retired ids (`llama-3.1-8b-instant`, `gemini-2.0-flash`, `gemini-1.5-*`) or map them to served defaults; verify `gemini-4-hydrogen` upstream or drop it from UI/providers.
7. **Test DB isolation:** scratch DB for `drop_all` fixtures so demo data survives test runs (this pass's signup key was wiped between sessions).

### Addendum — 2026-12-27 16:17:19 +05:30

Re-check stopped at provider-free probes by design: running process (started 16:14:09) loaded `backend/.env` (`LLM_MODE=real`, limit 10), so any chat probe would spend real quota. Fixed since baseline: UI default-key/signup provisioning, trace redaction unification, success-trace provider inference + cost fallback, Groq default model, refund seed team-scoping + composite model PK, fresh-ledger effective cap 3. Regressed/still open: eval mock-lock removed in working tree, cap ceiling raised to 10, JWT known default retained (local env unset), composite-PK migration still empty stub, stream traces absent, tests weakened to mask 1–2. Restart in mock mode and re-run skipped M1–M8 probes.
