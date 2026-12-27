from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppBaseException
from app.models.api_key import APIKey
from app.models.team import Team


class TeamRepository:
    """Data-access repository for Team and APIKey persistence."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_active_team_by_key_hash(self, key_hash: str) -> Team | None:
        """Fetch an active, unexpired Team by its hashed API key."""
        stmt = (
            select(APIKey)
            .options(selectinload(APIKey.team))
            .where(
                APIKey.key_hash == key_hash,
                APIKey.is_active.is_(True),
                or_(
                    APIKey.expires_at.is_(None),
                    APIKey.expires_at > datetime.now(UTC),
                ),
            )
        )
        try:
            result = await self._db.execute(stmt)
        except SQLAlchemyError as exc:
            raise AppBaseException("Team store unavailable", status_code=503) from exc
        api_key = result.scalar_one_or_none()
        return api_key.team if api_key is not None else None

    async def create_team_with_key(
        self,
        *,
        name: str,
        rpm_limit: int,
        budget_inr: float,
        blocked_topics: list[str],
        key_prefix: str,
        key_hash: str,
    ) -> Team:
        """Persist a new Team and its associated APIKey atomically."""
        try:
            team = Team(
                name=name,
                rpm_limit=rpm_limit,
                budget_inr=budget_inr,
                blocked_topics=blocked_topics,
            )
            self._db.add(team)
            await self._db.flush()

            api_key = APIKey(
                team_id=team.id,
                key_prefix=key_prefix,
                key_hash=key_hash,
                is_active=True,
            )
            self._db.add(api_key)
            await self._db.commit()
            return team
        except SQLAlchemyError as exc:
            await self._db.rollback()
            raise AppBaseException("Team store unavailable", status_code=503) from exc
