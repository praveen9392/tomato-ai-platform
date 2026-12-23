import logging

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppBaseException, AuthenticationError
from app.core.security import hash_api_key
from app.db.session import get_db
from app.models.api_key import APIKey
from app.models.team import Team
from app.repositories.team_repository import TeamRepository

logger = logging.getLogger(__name__)


async def authenticate_api_key(repo: TeamRepository, raw_key: str) -> Team:
    """Validate a raw API key via TeamRepository and return its owning Team."""
    try:
        key_hash = hash_api_key(raw_key)
        team = await repo.get_active_team_by_key_hash(key_hash)
        if team is None:
            raise AuthenticationError("Invalid or inactive API key")
        return team
    except AppBaseException as exc:
        logger.warning(
            "Centralized error in authentication service: %s",
            exc.message,
            exc_info=exc,
        )
        raise
    except Exception as exc:
        logger.error("Unexpected error in authentication service", exc_info=exc)
        raise


async def get_current_team(
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Team:
    """FastAPI dependency that authenticates Bearer token and returns the Team."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("Missing or malformed Authorization header")
    raw_key = authorization.removeprefix("Bearer ").strip()
    if not raw_key:
        raise AuthenticationError("Empty API key")
    team = await authenticate_api_key(TeamRepository(db), raw_key)
    key_hash = hash_api_key(raw_key)
    api_key_id = await db.scalar(select(APIKey.id).where(APIKey.key_hash == key_hash))
    request.state.api_key_id = api_key_id
    return team
