from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ProviderError
from app.models.real_provider_quota import RealProviderCall, RealProviderQuota


async def reserve_real_provider_attempt(
    db: AsyncSession,
    *,
    provider_name: str,
    model_name: str,
    request_id: str,
) -> RealProviderCall:
    """Atomically reserve one global real-provider call attempt in PostgreSQL.

    Seeds the singleton quota row safely, locks it with SELECT ... FOR UPDATE,
    clamps max_attempts to settings.REAL_PROVIDER_CALL_LIMIT, and blocks if
    used_attempts >= effective_max.
    """
    seed_stmt = (
        pg_insert(RealProviderQuota)
        .values(
            id=1,
            max_attempts=settings.REAL_PROVIDER_CALL_LIMIT,
            used_attempts=0,
            updated_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(index_elements=["id"])
    )
    await db.execute(seed_stmt)

    stmt = select(RealProviderQuota).where(RealProviderQuota.id == 1).with_for_update()
    result = await db.execute(stmt)
    quota = result.scalar_one_or_none()
    if quota is None:
        raise ProviderError("Global real-provider quota row missing", status_code=503)

    if settings.REAL_PROVIDER_CALL_LIMIT > 0:
        effective_max = min(quota.max_attempts, settings.REAL_PROVIDER_CALL_LIMIT)
        if quota.used_attempts >= effective_max:
            raise ProviderError(
                f"Global real-provider call limit ({effective_max}) reached",
                status_code=429,
            )

    quota.used_attempts += 1
    quota.updated_at = datetime.now(UTC)

    call_record = RealProviderCall(
        provider_name=provider_name,
        model_name=model_name,
        request_id=request_id,
        outcome="reserved",
        is_real_call=True,
    )
    db.add(call_record)
    await db.commit()
    await db.refresh(call_record)
    return call_record


async def complete_attempt(
    db: AsyncSession,
    call_record: RealProviderCall,
    *,
    outcome: str,
    http_status: int | None = None,
) -> None:
    """Record the final outcome of a reserved real-provider attempt."""
    call_record.outcome = outcome
    call_record.http_status = http_status
    await db.commit()
