import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.prompt import PromptTemplate, PromptVersion


async def create_prompt_version(
    db: AsyncSession,
    *,
    team_id: uuid.UUID,
    name: str,
    content: str,
    variables: list[str] | None = None,
    metadata: dict[str, object] | None = None,
    description: str | None = None,
    created_by: str | None = None,
) -> PromptVersion:
    """Create a new prompt version without altering the currently active version."""
    stmt = select(PromptTemplate).where(
        PromptTemplate.team_id == team_id,
        PromptTemplate.name == name,
    )
    template = (await db.execute(stmt)).scalar_one_or_none()
    if template is None:
        template = PromptTemplate(team_id=team_id, name=name, description=description)
        db.add(template)
        await db.flush()

    max_ver_stmt = select(func.max(PromptVersion.version)).where(
        PromptVersion.prompt_id == template.id
    )
    max_ver = (await db.execute(max_ver_stmt)).scalar_one_or_none() or 0

    version = PromptVersion(
        prompt_id=template.id,
        version=max_ver + 1,
        content=content,
        variables=variables or [],
        metadata_json=metadata or {},
        is_active=False,
        created_by=created_by,
    )
    db.add(version)
    await db.commit()
    await db.refresh(version)
    return version


async def promote_prompt_version(
    db: AsyncSession,
    *,
    team_id: uuid.UUID,
    name: str,
    version_number: int,
    promoted_by: str,
) -> PromptVersion:
    """Promote a prompt version to active, recording who promoted it and when."""
    template = (
        await db.execute(
            select(PromptTemplate).where(
                PromptTemplate.team_id == team_id,
                PromptTemplate.name == name,
            )
        )
    ).scalar_one_or_none()
    if template is None:
        raise NotFoundError(f"Prompt '{name}' not found for team '{team_id}'")

    versions = (
        (await db.execute(select(PromptVersion).where(PromptVersion.prompt_id == template.id)))
        .scalars()
        .all()
    )

    target: PromptVersion | None = None
    for ver in versions:
        if ver.version == version_number:
            target = ver
        elif ver.is_active:
            ver.is_active = False

    if target is None:
        raise NotFoundError(f"Version {version_number} not found for prompt '{name}'")

    target.is_active = True
    target.promoted_by = promoted_by
    target.promoted_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(target)
    return target


async def list_prompts(db: AsyncSession, *, team_id: uuid.UUID) -> list[dict[str, object]]:
    """List all prompt templates for a team along with their active version number."""
    templates = (
        (
            await db.execute(
                select(PromptTemplate)
                .where(PromptTemplate.team_id == team_id)
                .order_by(PromptTemplate.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    results: list[dict[str, object]] = []
    for tmpl in templates:
        active_ver = (
            await db.execute(
                select(PromptVersion.version).where(
                    PromptVersion.prompt_id == tmpl.id,
                    PromptVersion.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        results.append(
            {
                "id": tmpl.id,
                "team_id": tmpl.team_id,
                "name": tmpl.name,
                "description": tmpl.description,
                "created_at": tmpl.created_at,
                "active_version": active_ver,
            }
        )
    return results


async def get_prompt_versions(
    db: AsyncSession, *, team_id: uuid.UUID, name: str
) -> list[PromptVersion]:
    """Return all versions for a named prompt scoped to a team."""
    template = (
        await db.execute(
            select(PromptTemplate).where(
                PromptTemplate.team_id == team_id,
                PromptTemplate.name == name,
            )
        )
    ).scalar_one_or_none()
    if template is None:
        raise NotFoundError(f"Prompt '{name}' not found for team '{team_id}'")

    return list(
        (
            await db.execute(
                select(PromptVersion)
                .where(PromptVersion.prompt_id == template.id)
                .order_by(PromptVersion.version.asc())
            )
        )
        .scalars()
        .all()
    )


async def get_prompt_version(
    db: AsyncSession, *, team_id: uuid.UUID, name: str, version_number: int
) -> PromptVersion:
    """Fetch a specific version of a named prompt for a team."""
    versions = await get_prompt_versions(db, team_id=team_id, name=name)
    for ver in versions:
        if ver.version == version_number:
            return ver
    raise NotFoundError(f"Version {version_number} not found for prompt '{name}'")
