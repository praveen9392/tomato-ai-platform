from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "Tomato AI Platform"
    APP_ENV: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str

    # Provider execution mode and real-call safety gates
    LLM_MODE: Literal["mock", "real"] = "mock"
    ALLOW_REAL_PROVIDER_CALLS: bool = False
    REAL_PROVIDER_CALL_LIMIT: int = Field(0, ge=0)
    REAL_PROVIDER_RETRIES: int = Field(0, ge=0, le=0)

    GOOGLE_API_KEY: SecretStr | None = None
    GROQ_API_KEY: SecretStr | None = None
    GEMINI_API_KEY: SecretStr | None = None
    COHERE_API_KEY: SecretStr | None = None
    MISTRAL_API_KEY: SecretStr | None = None

    EVAL_ENDPOINTS_ENABLED: bool = False
    REQUEST_TIMEOUT_SECONDS: float = 30.0
    JWT_SECRET: SecretStr = Field(..., min_length=32)
    SEMANTIC_CACHE_THRESHOLD: float = Field(0.85, ge=0.0, le=1.0)
    SEMANTIC_CACHE_TTL_SECONDS: int = Field(300, ge=1)

    @model_validator(mode="after")
    def validate_real_mode_safeguards(self) -> "Settings":
        """Block real mode unless ALLOW_REAL_PROVIDER_CALLS is explicitly enabled."""
        if self.LLM_MODE == "real" and not self.ALLOW_REAL_PROVIDER_CALLS:
            raise ValueError("LLM_MODE='real' requires ALLOW_REAL_PROVIDER_CALLS=true")
        secret = self.JWT_SECRET.get_secret_value()
        lowered = secret.lower()
        if (
            "change-me" in lowered
            or "dev-jwt-secret" in lowered
            or "replace-me" in lowered
            or len(set(secret)) < 8
        ):
            raise ValueError("JWT_SECRET must be a strong non-default random secret")
        return self

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


settings = get_settings()
