import logging
import time
import uuid
from collections import defaultdict, deque

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import RateLimitOrBudgetError
from app.models.team import Team
from app.models.usage_record import UsageRecord

logger = logging.getLogger(__name__)

# Deterministic INR per 1K tokens by provider/model for cost estimation
_COST_PER_1K_TOKENS_INR: dict[str, float] = {
    "gemini": 0.015,
    "groq": 0.010,
    "mistral": 0.020,
    "mock": 0.005,
}


def estimate_cost_inr(provider_name: str, total_tokens: int) -> float:
    """Estimate request cost in INR from provider rate and total tokens."""
    rate = _COST_PER_1K_TOKENS_INR.get(provider_name, 0.015)
    return round((max(total_tokens, 0) / 1000.0) * rate, 6)


class SlidingWindowRateLimiter:
    """In-memory sliding-window requests-per-minute (RPM) limiter per API key."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self._window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key_identifier: str, rpm_limit: int) -> None:
        """Raise RateLimitOrBudgetError (429) if key_identifier exceeds rpm_limit."""
        if rpm_limit <= 0:
            raise RateLimitOrBudgetError("RPM limit is set to 0; requests are blocked")

        now = time.monotonic()
        cutoff = now - self._window_seconds
        bucket = self._requests[key_identifier]

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= rpm_limit:
            raise RateLimitOrBudgetError(
                f"Rate limit exceeded: {rpm_limit} requests per minute allowed"
            )

        bucket.append(now)


async def check_team_budgets(
    db: AsyncSession | None,
    team: Team,
    estimated_tokens: int = 0,
) -> None:
    """Verify that the team has not exceeded its token or INR spend budget."""
    if db is None:
        logger.warning(
            "budget check skipped: no db session (team_id=%s)", getattr(team, "id", None)
        )
        return
    if not isinstance(getattr(team, "id", None), uuid.UUID):
        logger.warning("budget check skipped: non-UUID team id (%r)", getattr(team, "id", None))
        return

    stmt = select(
        func.coalesce(func.sum(UsageRecord.total_tokens), 0),
        func.coalesce(func.sum(UsageRecord.estimated_cost_inr), 0.0),
    ).where(UsageRecord.team_id == team.id)

    result = await db.execute(stmt)
    used_tokens, used_inr = result.one()

    projected_tokens = int(used_tokens) + max(estimated_tokens, 0)
    if projected_tokens > int(team.token_budget) or int(used_tokens) >= int(team.token_budget):
        raise RateLimitOrBudgetError(
            f"Team token budget exceeded ({int(used_tokens)}/{int(team.token_budget)} tokens)"
        )

    # Project this request's INR cost (cheapest-rate estimate) so a request
    # that itself crosses the INR budget is rejected, not just the next one.
    projected_inr = float(used_inr) + estimate_cost_inr("groq", estimated_tokens)
    if float(used_inr) >= float(team.budget_inr) or projected_inr > float(team.budget_inr):
        raise RateLimitOrBudgetError(
            f"Team INR spend budget exceeded "
            f"({float(used_inr):.4f}/{float(team.budget_inr):.2f} INR)"
        )


async def record_usage(
    db: AsyncSession | None,
    *,
    team_id: uuid.UUID,
    api_key_id: uuid.UUID | None,
    request_id: str,
    provider_name: str,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
) -> UsageRecord | None:
    """Persist and commit a UsageRecord for the completed request."""
    if db is None:
        logger.warning("usage recording skipped: no db session (team_id=%s)", team_id)
        return None
    if not isinstance(team_id, uuid.UUID):
        logger.warning("usage recording skipped: non-UUID team id (%r)", team_id)
        return None

    is_simulated = settings.LLM_MODE == "mock" or provider_name == "mock"
    cost_inr = estimate_cost_inr(provider_name, total_tokens)

    record = UsageRecord(
        team_id=team_id,
        api_key_id=api_key_id,
        request_id=request_id,
        provider_name=provider_name,
        model_name=model_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        estimated_cost_inr=cost_inr,
        is_simulated=is_simulated,
    )
    db.add(record)
    await db.commit()
    return record
