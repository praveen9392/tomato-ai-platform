# Non-Functional Requirements

- **Security**: Secrets live only in `.env` / environment variables (`SecretStr` in Pydantic); team API keys are SHA-256 hashed; validation errors strip raw input.
- **Reliability**: Explicit DB pool/connect timeouts (`pool_timeout=10`, `connect_args={"timeout": 5}`) and bounded `/health/ready` (`3.0s`).
- **Maintainability**: Clean layered architecture (`api/` -> `services/` -> `repositories/` / `providers/`), enforced via `ruff`, `black`, `mypy`, and `clean-production-python` audit.
