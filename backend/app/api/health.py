import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/live")
async def liveness() -> dict[str, str]:
    """Return process liveness status."""
    return {
        "status": "alive",
        "service": "tomato-ai-platform",
    }


@router.get("/ready")
async def readiness(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Verify database connectivity for readiness checks."""
    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=3.0)
        return {
            "status": "ready",
            "database": "connected",
        }
    except Exception as exc:
        logger.warning("Readiness check failed: %s", exc, exc_info=exc)
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from exc
