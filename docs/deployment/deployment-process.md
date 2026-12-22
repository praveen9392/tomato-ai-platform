# Deployment Process

1. Provision PostgreSQL and configure server-side `.env` / secrets (`LLM_MODE=mock` by default).
2. Run `alembic upgrade head`.
3. Start the FastAPI service and verify `GET /health/live` and `GET /health/ready`.
