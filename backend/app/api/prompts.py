from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.prompt import PromptVersion
from app.models.team import Team
from app.schemas.prompt import (
    PromptCreateRequest,
    PromptPromoteRequest,
    PromptTemplateResponse,
    PromptVersionResponse,
)
from app.services import prompt_service
from app.services.authentication import get_current_team

router = APIRouter(prefix="/v1/prompts", tags=["Prompts"])


def _to_version_response(ver: PromptVersion) -> PromptVersionResponse:
    return PromptVersionResponse(
        id=ver.id,
        version=ver.version,
        content=ver.content,
        variables=ver.variables,
        metadata=ver.metadata_json,
        is_active=ver.is_active,
        created_by=ver.created_by,
        promoted_by=ver.promoted_by,
        promoted_at=ver.promoted_at,
        created_at=ver.created_at,
    )


@router.post("", response_model=PromptVersionResponse, status_code=status.HTTP_201_CREATED)
async def create_prompt(
    payload: PromptCreateRequest,
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> PromptVersionResponse:
    """Create a new prompt or a new version of an existing prompt."""
    ver = await prompt_service.create_prompt_version(
        db,
        team_id=team.id,
        name=payload.name,
        content=payload.content,
        variables=payload.variables,
        metadata=payload.metadata,
        description=payload.description,
        created_by=f"team:{team.name}",
    )
    return _to_version_response(ver)


@router.get("", response_model=list[PromptTemplateResponse])
async def list_prompts(
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> list[PromptTemplateResponse]:
    """List all prompt templates for the authenticated team."""
    items = await prompt_service.list_prompts(db, team_id=team.id)
    return [PromptTemplateResponse(**item) for item in items]


@router.get("/{name}/versions", response_model=list[PromptVersionResponse])
async def list_prompt_versions(
    name: str,
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> list[PromptVersionResponse]:
    """List all versions of a named prompt."""
    versions = await prompt_service.get_prompt_versions(db, team_id=team.id, name=name)
    return [_to_version_response(v) for v in versions]


@router.post("/{name}/versions/{version}/promote", response_model=PromptVersionResponse)
async def promote_prompt_version(
    name: str,
    version: int,
    payload: PromptPromoteRequest,
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> PromptVersionResponse:
    """Promote a specific prompt version to active without redeployment."""
    ver = await prompt_service.promote_prompt_version(
        db,
        team_id=team.id,
        name=name,
        version_number=version,
        promoted_by=f"team:{team.name}",
    )
    return _to_version_response(ver)
