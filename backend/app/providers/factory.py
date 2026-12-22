from app.providers.base import LLMProvider
from app.providers.gemini import GeminiProvider
from app.providers.mistral import MistralProvider


class ProviderFactory:
    """Registry and factory for LLM provider adapters."""

    _registry: dict[str, type[LLMProvider]] = {
        "gemini": GeminiProvider,
        "mistral": MistralProvider,
    }

    @classmethod
    def create_all(cls) -> list[LLMProvider]:
        """Instantiate all registered LLM providers."""
        return [provider_cls() for provider_cls in cls._registry.values()]
