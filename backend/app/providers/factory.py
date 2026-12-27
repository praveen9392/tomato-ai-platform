from app.core.config import settings
from app.providers.base import LLMProvider
from app.providers.cohere import CohereProvider
from app.providers.gemini import GeminiProvider
from app.providers.groq import GroqProvider
from app.providers.mock import MockProvider


class ProviderFactory:
    """Registry and factory for LLM provider adapters."""

    @classmethod
    def create_all(cls) -> list[LLMProvider]:
        """Instantiate providers based on LLM_MODE (mock by default)."""
        if settings.LLM_MODE == "mock":
            return [
                MockProvider(
                    name="gemini",
                    default_model=GeminiProvider.default_model,
                    supported_models=GeminiProvider.supported_models,
                ),
                MockProvider(
                    name="groq",
                    default_model=GroqProvider.default_model,
                    supported_models=GroqProvider.supported_models,
                ),
                MockProvider(
                    name="cohere",
                    default_model=CohereProvider.default_model,
                    supported_models=CohereProvider.supported_models,
                ),
            ]
        return [GeminiProvider(), GroqProvider(), CohereProvider()]
