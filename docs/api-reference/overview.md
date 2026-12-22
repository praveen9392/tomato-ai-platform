# API Reference Overview

- `GET /health/live` — Process liveness probe.
- `GET /health/ready` — PostgreSQL readiness probe (`SELECT 1`, 3.0s timeout).
- `POST /v1/chat/completions` — OpenAI-compatible chat completions (non-streaming & SSE `stream: true`, `model: "auto"`, `X-Tomato-Chaos: fail-provider=<name>`).
- `POST /api/eval/team` — Create an evaluation team and return its one-time API key (when `EVAL_ENDPOINTS_ENABLED=true`).
- `GET /api/eval/providers` — List registered provider names (`["gemini", "groq"]`).
