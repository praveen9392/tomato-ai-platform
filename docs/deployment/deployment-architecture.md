# Deployment Architecture

## Free-Tier Production Topology

| Tier | Service | Root / Config | Build & Start | Persistence & Scaling Notes |
|---|---|---|---|---|
| **Frontend (SPA + 3D)** | **Vercel** (Hobby Free) | `frontend/`, `frontend/vercel.json` | `npm run build` → `dist/` | Global CDN; `/v1/*`, `/api/*`, `/health/*` rewritten to Render backend |
| **Backend API + Worker** | **Render** (Free Web Service) | `backend/`, `render.yaml` | `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` | Runs FastAPI + background `asyncio.Queue` trace worker in-process |
| **Database** | **Neon** (Free Postgres) | `DATABASE_URL` (`postgresql+asyncpg://...`) | Managed PostgreSQL 16 | Persistent across all redeploys; `alembic upgrade head` on boot |

## Environment & Security Checklist
- `JWT_SECRET`: Dedicated random secret (never `DATABASE_URL`).
- `LLM_MODE` / `ALLOW_REAL_PROVIDER_CALLS`: Set to `real` / `true` only when real provider keys (`GROQ_API_KEY`, `GEMINI_API_KEY`) are configured.
- `REAL_PROVIDER_CALL_LIMIT`: Hard-capped in `Settings` (`0..10`) and enforced via PostgreSQL `SELECT ... FOR UPDATE`.
