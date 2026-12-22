# Monitoring

- Structured JSON logging with `X-Request-ID` correlation (`app/core/logging.py`, `app/main.py`).
- Health probes: `GET /health/live` and `GET /health/ready`.
- Real-provider quota usage tracked in PostgreSQL (`real_provider_quota` and `real_provider_calls`).
