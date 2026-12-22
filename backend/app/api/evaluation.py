import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppBaseException
from app.db.session import get_db
from app.repositories.team_repository import TeamRepository
from app.schemas.evaluation import (
    EvalProvidersResponse,
    EvalTeamCreateRequest,
    EvalTeamCreateResponse,
)
from app.services.routing_service import RoutingService
from app.services.team_service import TeamService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


def _ensure_eval_enabled() -> None:
    if not settings.EVAL_ENDPOINTS_ENABLED:
        raise HTTPException(status_code=404, detail="Evaluation endpoints are disabled")


def get_team_service(db: AsyncSession = Depends(get_db)) -> TeamService:
    """Dependency provider for TeamService."""
    return TeamService(TeamRepository(db))


@router.post("/team", response_model=EvalTeamCreateResponse)
async def create_eval_team(
    payload: EvalTeamCreateRequest | None = None,
    team_service: TeamService = Depends(get_team_service),
) -> EvalTeamCreateResponse:
    """Create an evaluation team and return its generated API key."""
    _ensure_eval_enabled()
    try:
        logger.info("POST /api/eval/team started")
        raw_key = await team_service.create_eval_team(payload or EvalTeamCreateRequest())
        return EvalTeamCreateResponse(api_key=raw_key)
    except AppBaseException:
        logger.info("Centralized exception detected; passing to global handler")
        raise
    except Exception as exc:
        logger.error("Non-centralized error in API layer", exc_info=exc)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred in the API layer",
        ) from exc


@router.get("/providers", response_model=EvalProvidersResponse)
async def list_eval_providers() -> EvalProvidersResponse:
    """Return available provider names matching X-Tomato-Chaos."""
    _ensure_eval_enabled()
    routing = RoutingService()
    return EvalProvidersResponse(providers=routing.list_provider_names())
