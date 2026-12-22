# Configuration

Copy `backend/.env.example` to `backend/.env`. Never commit `.env`.

- `LLM_MODE=mock` (default) or `real` (requires `ALLOW_REAL_PROVIDER_CALLS=true`).
- `REAL_PROVIDER_CALL_LIMIT=3` (bounded `0..3`), `REAL_PROVIDER_RETRIES=0`.
- `GOOGLE_API_KEY`, `GROQ_API_KEY` (`SecretStr`, server-side `.env` only).
