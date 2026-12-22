# Troubleshooting

- **`503 Database is unavailable` on `/health/ready`**: Verify PostgreSQL is running and `DATABASE_URL` in `backend/.env` is reachable.
- **`LLM_MODE='real' requires ALLOW_REAL_PROVIDER_CALLS=true`**: Both flags must be set in `backend/.env` for controlled smoke tests.
- **`429 Global real-provider call limit (3) reached`**: The global PostgreSQL quota has been exhausted.
