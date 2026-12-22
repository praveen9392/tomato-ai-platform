# Integration Design

- **Google Gemini**: `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `x-goog-api-key` header.
- **Groq**: `https://api.groq.com/openai/v1/chat/completions` with `Authorization: Bearer` header.
- Both adapters are disabled unless `LLM_MODE=real` and `ALLOW_REAL_PROVIDER_CALLS=true`, and every real call (including streaming) reserves quota in PostgreSQL first.
