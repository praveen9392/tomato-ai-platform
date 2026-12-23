import logging
import uuid
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    NoAvailableProviderError,
    PolicyViolationError,
    ProviderError,
)
from app.models.real_provider_quota import RealProviderCall
from app.models.team import Team
from app.providers.base import LLMProvider
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.governance_service import (
    SlidingWindowRateLimiter,
    check_team_budgets,
    record_usage,
)
from app.services.guardrails_service import (
    check_blocked_topics,
    redact_request_pii,
    validate_or_repair_response,
)
from app.services.quota_service import complete_attempt, reserve_real_provider_attempt
from app.services.resilience import CircuitBreaker, retry_async
from app.services.routing_service import RoutingService, parse_chaos_header
from app.services.semantic_cache import SemanticCacheService

logger = logging.getLogger(__name__)


class GatewayService:
    """Orchestrates policy checks, routing, resilience, quota, and fallbacks."""

    def __init__(
        self,
        routing_service: RoutingService | None = None,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        semantic_cache: SemanticCacheService | None = None,
    ) -> None:
        self._routing = routing_service or RoutingService()
        self._rate_limiter = rate_limiter or SlidingWindowRateLimiter()
        self._cache = semantic_cache or SemanticCacheService()
        self._breakers: dict[str, CircuitBreaker] = {}

    def cache_metrics(self) -> dict[str, float | int]:
        """Return semantic cache hit/miss metrics."""
        return self._cache.metrics()

    def _get_breaker(self, provider_name: str) -> CircuitBreaker:
        if provider_name not in self._breakers:
            self._breakers[provider_name] = CircuitBreaker()
        return self._breakers[provider_name]

    def _check_blocked_topics(self, team: Team, request: ChatCompletionRequest) -> None:
        blocked = [topic.lower() for topic in (team.blocked_topics or [])]
        if not blocked:
            return
        for msg in request.messages:
            if not msg.content:
                continue
            lowered = msg.content.lower()
            for topic in blocked:
                if topic in lowered:
                    raise PolicyViolationError(f"Request blocked by team policy: '{topic}'")

    def _validate_chaos_target(self, chaos_header: str | None) -> str | None:
        chaos_target = parse_chaos_header(chaos_header)
        if chaos_target is not None:
            known = set(self._routing.list_provider_names())
            if chaos_target not in known:
                raise PolicyViolationError(f"Unknown chaos provider '{chaos_target}'")
        return chaos_target

    async def _invoke_provider(
        self,
        provider: LLMProvider,
        model_name: str,
        request: ChatCompletionRequest,
        *,
        chaos_target: str | None,
        db: AsyncSession | None,
        request_id: str,
    ) -> ChatCompletionResponse:
        breaker = self._get_breaker(provider.name)
        if not breaker.allow_request():
            raise ProviderError(f"Circuit breaker open for '{provider.name}'", status_code=503)

        if chaos_target == provider.name:
            breaker.record_failure()
            raise ProviderError(
                f"Chaos simulated failure for provider '{provider.name}'",
                status_code=503,
            )

        is_real = settings.LLM_MODE == "real"
        call_record = None
        if is_real:
            if db is None:
                raise ProviderError(
                    "Database session required for real-provider quota",
                    status_code=503,
                )
            call_record = await reserve_real_provider_attempt(
                db,
                provider_name=provider.name,
                model_name=model_name,
                request_id=request_id,
            )

        try:
            response = await retry_async(
                lambda: provider.chat_completion(request, model_override=model_name),
                max_retries=0 if is_real else 1,
            )
            breaker.record_success()
            if call_record is not None and db is not None:
                await complete_attempt(db, call_record, outcome="success", http_status=200)
            return response
        except ProviderError as exc:
            breaker.record_failure()
            if call_record is not None and db is not None:
                await complete_attempt(
                    db,
                    call_record,
                    outcome="http_error",
                    http_status=exc.status_code,
                )
            raise

    async def _preflight_governance(
        self,
        team: Team,
        request: ChatCompletionRequest,
        db: AsyncSession | None,
        api_key_id: uuid.UUID | None,
    ) -> ChatCompletionRequest:
        """Run blocked-topic, PII redaction, budget, and RPM checks."""
        check_blocked_topics(team, request)
        sanitized_request = redact_request_pii(request)
        est_tokens = sum(max(1, len((m.content or "").split())) for m in sanitized_request.messages)
        await check_team_budgets(db, team, estimated_tokens=est_tokens)
        self._rate_limiter.check_and_record(
            str(api_key_id or team.id), getattr(team, "rpm_limit", 60)
        )
        return sanitized_request

    async def chat_completion(
        self,
        team: Team,
        request: ChatCompletionRequest,
        chaos_header: str | None = None,
        db: AsyncSession | None = None,
        request_id: str | None = None,
        api_key_id: uuid.UUID | None = None,
    ) -> ChatCompletionResponse:
        """Execute a non-streaming chat completion with governance, cache, and guardrails."""
        sanitized_request = await self._preflight_governance(team, request, db, api_key_id)

        chaos_target = self._validate_chaos_target(chaos_header)
        if chaos_target is None:
            cached = self._cache.lookup(team.id, sanitized_request)
            if cached is not None:
                return cached

        req_id = request_id or uuid.uuid4().hex
        candidates = self._routing.select_candidates(sanitized_request.model, team.routing_policy)
        if not candidates:
            raise NoAvailableProviderError("No providers available for request")

        last_error: ProviderError | None = None
        for provider, model_name in candidates:
            try:
                response = await self._invoke_provider(
                    provider,
                    model_name,
                    sanitized_request,
                    chaos_target=chaos_target,
                    db=db,
                    request_id=req_id,
                )
                response = await validate_or_repair_response(
                    response, sanitized_request.response_format
                )
                await record_usage(
                    db,
                    team_id=team.id,
                    api_key_id=api_key_id,
                    request_id=req_id,
                    provider_name=provider.name,
                    model_name=model_name,
                    prompt_tokens=response.usage.prompt_tokens,
                    completion_tokens=response.usage.completion_tokens,
                    total_tokens=response.usage.total_tokens,
                )
                if chaos_target is None:
                    self._cache.store(team.id, sanitized_request, response)
                return response
            except ProviderError as exc:
                last_error = exc
                logger.warning("Provider %s failed: %s", provider.name, exc.message, exc_info=exc)
                if settings.LLM_MODE == "real":
                    raise

        raise NoAvailableProviderError(
            f"All providers failed: {last_error.message if last_error else 'unknown error'}"
        )

    async def prepare_stream(
        self,
        team: Team,
        request: ChatCompletionRequest,
        chaos_header: str | None = None,
        db: AsyncSession | None = None,
        request_id: str | None = None,
        api_key_id: uuid.UUID | None = None,
    ) -> tuple[LLMProvider, str, RealProviderCall | None, ChatCompletionRequest]:
        """Pre-flight governance, PII redaction, chaos, breaker, and real-mode quota."""
        sanitized_request = await self._preflight_governance(team, request, db, api_key_id)
        chaos_target = self._validate_chaos_target(chaos_header)
        req_id = request_id or uuid.uuid4().hex
        candidates = self._routing.select_candidates(sanitized_request.model, team.routing_policy)
        for provider, model_name in candidates:
            breaker = self._get_breaker(provider.name)
            if chaos_target == provider.name:
                breaker.record_failure()
                if settings.LLM_MODE == "real":
                    raise ProviderError(
                        f"Chaos simulated failure for provider '{provider.name}'",
                        status_code=503,
                    )
                continue
            if breaker.allow_request():
                call_record = None
                if settings.LLM_MODE == "real":
                    if db is None:
                        raise ProviderError(
                            "Database session required for real-provider quota",
                            status_code=503,
                        )
                    call_record = await reserve_real_provider_attempt(
                        db,
                        provider_name=provider.name,
                        model_name=model_name,
                        request_id=req_id,
                    )
                return provider, model_name, call_record, sanitized_request
        raise NoAvailableProviderError("All providers unavailable for streaming")

    async def stream_chat_completion(
        self,
        provider: LLMProvider,
        model_name: str,
        request: ChatCompletionRequest,
        db: AsyncSession | None = None,
        call_record: RealProviderCall | None = None,
        team: Team | None = None,
        api_key_id: uuid.UUID | None = None,
        request_id: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream SSE chunks from the pre-selected provider without mid-stream switching."""
        breaker = self._get_breaker(provider.name)
        chunk_count = 0
        try:
            async for chunk in provider.stream_chat_completion(request, model_override=model_name):
                chunk_count += 1
                yield chunk
            breaker.record_success()
            if call_record is not None and db is not None:
                await complete_attempt(db, call_record, outcome="success", http_status=200)
            if team is not None:
                prompt_tokens = sum(
                    max(1, len((m.content or "").split())) for m in request.messages
                )
                completion_tokens = max(1, chunk_count)
                await record_usage(
                    db,
                    team_id=team.id,
                    api_key_id=api_key_id,
                    request_id=request_id or uuid.uuid4().hex,
                    provider_name=provider.name,
                    model_name=model_name,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                )
        except ProviderError as exc:
            breaker.record_failure()
            if call_record is not None and db is not None:
                await complete_attempt(
                    db,
                    call_record,  # type: ignore[arg-type]
                    outcome="http_error",
                    http_status=exc.status_code,
                )
            raise
