from dataclasses import dataclass

from app.core.exceptions import PolicyViolationError
from app.providers.base import LLMProvider
from app.providers.factory import ProviderFactory


@dataclass(frozen=True)
class ProviderMetrics:
    """Routing metrics for a provider's default model."""

    cost_per_1k_inr: float
    latency_ms: int
    quality_score: float


# Distinct orderings: cheapest -> gemini, fastest -> groq, best_quality -> groq.
PROVIDER_CATALOG: dict[str, ProviderMetrics] = {
    "gemini": ProviderMetrics(cost_per_1k_inr=0.04, latency_ms=240, quality_score=0.88),
    "groq": ProviderMetrics(cost_per_1k_inr=0.05, latency_ms=110, quality_score=0.92),
    "cohere": ProviderMetrics(cost_per_1k_inr=0.06, latency_ms=210, quality_score=0.91),
    "mistral": ProviderMetrics(cost_per_1k_inr=0.12, latency_ms=260, quality_score=0.90),
}

VALID_POLICIES: frozenset[str] = frozenset({"cheapest", "fastest", "best_quality"})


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

        if routing_policy not in VALID_POLICIES:
            raise PolicyViolationError(f"Unsupported routing policy: '{routing_policy}'")

        def _sort_key(p: LLMProvider) -> tuple[float, ...]:
            metrics = PROVIDER_CATALOG.get(
                p.name, ProviderMetrics(cost_per_1k_inr=1.0, latency_ms=500, quality_score=0.5)
            )
            if routing_policy == "cheapest":
                return (metrics.cost_per_1k_inr, float(metrics.latency_ms))
            if routing_policy == "fastest":
                return (float(metrics.latency_ms), metrics.cost_per_1k_inr)
            return (-metrics.quality_score, metrics.cost_per_1k_inr)

        ordered = sorted(self._providers.values(), key=_sort_key)
        return [(p, p.default_model) for p in ordered]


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
