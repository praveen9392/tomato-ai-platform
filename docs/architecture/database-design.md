# Database Design

PostgreSQL tables managed via Alembic (`backend/alembic/versions/`):

- `teams`: Team metadata, `rpm_limit`, `budget_inr`, `routing_policy`, `blocked_topics`.
- `api_keys`: `team_id` (FK), `key_prefix`, `key_hash` (SHA-256, unique), `is_active`.
- `usage_records`: Per-request token and INR cost accounting (`is_simulated` flag).
- `real_provider_quota`: Singleton row (`id=1`) with `max_attempts` and `used_attempts`.
- `real_provider_calls`: Audit ledger (`provider_name`, `model_name`, `request_id`, `outcome`, `http_status`, `is_real_call`).
- `lookup_types` & `lookup_values`: Database-backed lookup categories and values.
