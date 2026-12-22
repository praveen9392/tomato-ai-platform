# Backend Design

- **Framework**: FastAPI + Pydantic v2 + SQLAlchemy 2.0 Async (`asyncpg`).
- **Error Handling**: Centralized `AppBaseException` handler, `RequestValidationError` handler (strips `input` to prevent prompt/PII echo), and generic `Exception` handler in `app/main.py`.
- **Provider Abstraction**: `LLMProvider` Protocol in `app/providers/base.py` implemented by `MockProvider`, `GeminiProvider`, and `GroqProvider`.
