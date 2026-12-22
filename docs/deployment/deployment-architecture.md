# Deployment Architecture

- **Backend**: FastAPI + Uvicorn/Gunicorn behind a reverse proxy.
- **Database**: PostgreSQL with Alembic migrations (`alembic upgrade head`).
- **Secrets**: Injected via `.env` / platform secret manager; never stored in PostgreSQL or frontend.
