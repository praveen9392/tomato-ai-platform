# Tomato AI Platform — Enterprise Multi-Tenant LLM Gateway

Tomato AI Platform is a production-oriented, multi-tenant LLM Gateway and AI Operations console built with **FastAPI**, **PostgreSQL (SQLAlchemy + Alembic)**, and **React + Vite + TypeScript + Three.js**.

## Core Features
- **Authentication & API Keys (`/v1/auth/*`)**: JWT-based user Sign Up / Sign In, automatic workspace provisioning, and scoped Bearer API keys with configurable expiration (`7 / 30 / 90` days) and revocation.
- **OpenAI-Compatible Gateway (`/v1/chat/completions`)**: Supports non-streaming & SSE streaming, tool calling, `model: "auto"` policy routing (`cheapest`, `fastest`, `best_quality`), circuit breakers, retries, and `X-Tomato-Chaos` fault injection.
- **Governance, Semantic Cache & Guardrails**: Per-team RPM & budget enforcement, tenant-isolated semantic cache, PII redaction (email, phone, PAN, Aadhaar, keys), blocked-topic filtering, and JSON-schema validation/repair.
- **Prompt Registry (`/v1/prompts`)**: Versioned prompt templates with `{{variables}}` and zero-downtime live promotion.
- **Evaluation Runner (`/v1/evals`)**: Side-by-side A/B comparison across prompt versions and models measuring accuracy, latency, and estimated INR cost.
- **Asynchronous Observability (`/v1/observability/*`)**: Non-blocking `asyncio.Queue` trace worker, redacted prompt previews, p50/p95 latency, error/cache-hit rates, team spend, and real-call quota tracking.
- **Refund-Resolution Reference Agent (`/v1/agents/refund/*`)**: Deterministic order/policy tools (`ORD-100`, `ORD-101`) paired with gateway-routed LLM resolution summaries.

## Local Setup
1. **Backend**:
   ```bash
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   alembic upgrade head
   uvicorn app.main:app --reload --port 8000
   ```
2. **Frontend**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

## Testing
```bash
cd backend
pytest tests -q
ruff check app tests
```

## Free-Tier Deployment
- **Database**: Neon (`neon.tech`) PostgreSQL (`postgresql+asyncpg://...`)
- **Backend**: Render (`render.yaml`)
- **Frontend**: Vercel (`frontend/vercel.json`)
