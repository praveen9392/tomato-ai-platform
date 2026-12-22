import logging
import uuid

from app.core.exceptions import AppBaseException
from app.core.security import generate_api_key
from app.repositories.team_repository import TeamRepository
from app.schemas.evaluation import EvalTeamCreateRequest

logger = logging.getLogger(__name__)


class TeamService:
    """Business logic for team provisioning and API key generation."""

    def __init__(self, repo: TeamRepository) -> None:
        self._repo = repo

    async def create_eval_team(self, payload: EvalTeamCreateRequest) -> str:
        """Create a new evaluation team and return its raw API key."""
        try:
            raw_key, key_prefix, key_hash = generate_api_key()
            await self._repo.create_team_with_key(
                name=f"eval-team-{uuid.uuid4().hex[:8]}",
                rpm_limit=payload.rpm,
                budget_inr=payload.budget_inr,
                blocked_topics=payload.blocked_topics,
                key_prefix=key_prefix,
                key_hash=key_hash,
            )
            return raw_key
        except AppBaseException as exc:
            logger.warning(
                "Centralized error in team service: %s",
                exc.message,
                exc_info=exc,
            )
            raise
        except Exception as exc:
            logger.error("Unexpected error in team service", exc_info=exc)
            raise
