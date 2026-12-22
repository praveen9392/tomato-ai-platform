from app.providers.base import LLMProvider
from app.providers.factory import ProviderFactory


class RoutingService:
    """Selects and orders LLM providers based on model name and team routing policy."""

    def __init__(self, providers: list[LLMProvider] | None = None) -> None:
        provider_list = providers or ProviderFactory.create_all()
        self._providers: dict[str, LLMProvider] = {p.name: p for p in provider_list}

    def list_provider_names(self) -> list[str]:
        """Return registered provider names."""
        return list(self._providers.keys())

    def select_candidates(
        self,
        model: str,
        routing_policy: str = "cheapest",
    ) -> list[tuple[LLMProvider, str]]:
        """Return ordered (provider, model_name) candidates with fallbacks."""
        for provider in self._providers.values():
            if model in provider.supported_models:
                others = [
                    (p, p.default_model)
                    for p in self._providers.values()
                    if p.name != provider.name
                ]
                return [(provider, model), *others]

        policy_order: dict[str, tuple[str, ...]] = {
            "cheapest": ("gemini", "mistral"),
            "fastest": ("gemini", "mistral"),
            "best_quality": ("mistral", "gemini"),
        }
        order = policy_order.get(routing_policy, ("gemini", "mistral"))
        candidates: list[tuple[LLMProvider, str]] = []
        for name in order:
            if name in self._providers:
                p = self._providers[name]
                candidates.append((p, p.default_model))
        for p in self._providers.values():
            if all(existing.name != p.name for existing, _ in candidates):
                candidates.append((p, p.default_model))
        return candidates


def parse_chaos_header(chaos_header: str | None) -> str | None:
    """Extract failing provider name from X-Tomato-Chaos: fail-provider=<name>."""
    if not chaos_header:
        return None
    prefix = "fail-provider="
    for part in chaos_header.split(","):
        cleaned = part.strip()
        if cleaned.startswith(prefix):
            return cleaned.removeprefix(prefix).strip() or None
    return None
