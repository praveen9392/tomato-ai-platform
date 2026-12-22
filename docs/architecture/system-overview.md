# System Overview

Tomato AI Platform is a layered FastAPI gateway backed by PostgreSQL:

- **API Layer** (`backend/app/api/`): `gateway.py`, `health.py`, `evaluation.py`.
- **Service Layer** (`backend/app/services/`): `GatewayService`, `RoutingService`, `quota_service`, `resilience`, `authentication`, `TeamService`.
- **Provider Layer** (`backend/app/providers/`): `LLMProvider` protocol with `MockProvider`, `GeminiProvider`, `GroqProvider`, and `ProviderFactory`.
- **Persistence Layer** (`backend/app/models/`, `backend/app/repositories/`): SQLAlchemy async models and Alembic migrations.
