import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.team import Team
from app.services import observability_service
from app.services.authentication import get_current_team

router = APIRouter(prefix="/v1/observability", tags=["Observability"])


class DashboardMetricsResponse(BaseModel):
    total_requests: int
    p50_latency_ms: float
    p95_latency_ms: float
    error_rate: float
    cache_hit_rate: float
    spend_by_team: dict[str, float]
    token_usage_by_team: dict[str, int]
    provider_distribution: dict[str, int]
    real_calls_used: int
    real_calls_remaining: int


class TraceEventResponse(BaseModel):
    id: int
    request_id: str
    team_id: uuid.UUID
    route: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_inr: float
    latency_ms: float
    cache_hit: bool
    fallback_used: bool
    retry_count: int
    status: str
    error_category: str | None
    redacted_prompt_preview: str | None
    created_at: datetime


@router.get("/metrics", response_model=DashboardMetricsResponse)
async def get_metrics(
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> DashboardMetricsResponse:
    """Return dashboard metrics scoped to the authenticated team."""
    metrics = await observability_service.get_dashboard_metrics(db, team_id=team.id)
    return DashboardMetricsResponse(**metrics)


@router.get("/traces", response_model=list[TraceEventResponse])
async def list_traces(
    limit: int = Query(default=50, ge=1, le=200),
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> list[TraceEventResponse]:
    """List recent trace events for the authenticated team."""
    events = await observability_service.list_traces(db, team_id=team.id, limit=limit)
    return [
        TraceEventResponse(
            id=e.id,
            request_id=e.request_id,
            team_id=e.team_id,
            route=e.route,
            provider=e.provider,
            model=e.model,
            input_tokens=e.input_tokens,
            output_tokens=e.output_tokens,
            estimated_cost_inr=e.estimated_cost_inr,
            latency_ms=e.latency_ms,
            cache_hit=e.cache_hit,
            fallback_used=e.fallback_used,
            retry_count=e.retry_count,
            status=e.status,
            error_category=e.error_category,
            redacted_prompt_preview=e.redacted_prompt_preview,
            created_at=e.created_at,
        )
        for e in events
    ]
