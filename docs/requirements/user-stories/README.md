# User Stories

- As a product team, I can authenticate with a team API key and call `POST /v1/chat/completions` with `model: "auto"` without managing provider SDKs.
- As a platform engineer, I can test fallbacks and circuit breakers deterministically in `mock` mode using `X-Tomato-Chaos`.
- As an operator, I am guaranteed that real-provider calls never exceed `REAL_PROVIDER_CALL_LIMIT=3`.
