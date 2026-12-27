import asyncio
import contextlib
import logging
import math
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionLocal
from app.models.real_provider_quota import RealProviderQuota
from app.models.trace import TraceEvent
from app.services.guardrails_service import redact_pii

logger = logging.getLogger(__name__)

_SECRET_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\btomato_sk_[A-Za-z0-9\-_]+"), "[REDACTED_KEY]"),
    (re.compile(r"\b(sk-|gsk_|AIza)[A-Za-z0-9\-_]{8,}"), "[REDACTED_KEY]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\+91[\-\s]?)?[6-9]\d{9}\b"), "[REDACTED_PHONE]"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[REDACTED_PAN]"),
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[REDACTED_AADHAAR]"),
]


def redact_sensitive_text(text: str | None, max_len: int = 200) -> str | None:
    """Redact API keys, tokens, and PII (email, phone, PAN, Aadhaar) before trace creation."""
    if not text:
        return text
    redacted = redact_pii(text)
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted[:max_len]


@dataclass(slots=True)
class TracePayload:
    request_id: str
    team_id: uuid.UUID
    route: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_inr: float
    latency_ms: float
    cache_hit: bool = False
    fallback_used: bool = False
    retry_count: int = 0
    status: str = "success"
    error_category: str | None = None
    redacted_prompt_preview: str | None = None


_trace_queue: asyncio.Queue[TracePayload] = asyncio.Queue(maxsize=1000)
_worker_task: asyncio.Task[None] | None = None


def emit_trace(
    *,
    request_id: str,
    team_id: uuid.UUID | None,
    route: str,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    estimated_cost_inr: float,
    latency_ms: float,
    cache_hit: bool = False,
    fallback_used: bool = False,
    retry_count: int = 0,
    status: str = "success",
    error_category: str | None = None,
    prompt_preview: str | None = None,
) -> None:
    """Enqueue a trace event without blocking the caller."""
    if team_id is None:
        return
    payload = TracePayload(
        request_id=request_id,
        team_id=team_id,
        route=route,
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_inr=estimated_cost_inr,
        latency_ms=latency_ms,
        cache_hit=cache_hit,
        fallback_used=fallback_used,
        retry_count=retry_count,
        status=status,
        error_category=error_category,
        redacted_prompt_preview=redact_sensitive_text(prompt_preview),
    )
    try:
        _trace_queue.put_nowait(payload)
    except asyncio.QueueFull:
        logger.warning("Trace queue full; dropping trace for request_id=%s", request_id)


async def _persist_trace(payload: TracePayload) -> None:
    async with AsyncSessionLocal() as session:
        event = TraceEvent(
            request_id=payload.request_id,
            team_id=payload.team_id,
            route=payload.route,
            provider=payload.provider,
            model=payload.model,
            input_tokens=payload.input_tokens,
            output_tokens=payload.output_tokens,
            estimated_cost_inr=payload.estimated_cost_inr,
            latency_ms=payload.latency_ms,
            cache_hit=payload.cache_hit,
            fallback_used=payload.fallback_used,
            retry_count=payload.retry_count,
            status=payload.status,
            error_category=payload.error_category,
            redacted_prompt_preview=payload.redacted_prompt_preview,
        )
        session.add(event)
        await session.commit()


async def _trace_worker_loop() -> None:
    while True:
        payload = await _trace_queue.get()
        try:
            await _persist_trace(payload)
        except Exception:
            logger.exception("Failed to persist trace event request_id=%s", payload.request_id)
        finally:
            _trace_queue.task_done()


def start_trace_worker() -> None:
    """Start the background trace persistence worker if not already running."""
    global _worker_task
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(_trace_worker_loop())


async def stop_trace_worker() -> None:
    """Cancel the background trace persistence worker cleanly."""
    global _worker_task
    if _worker_task is not None and not _worker_task.done():
        _worker_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _worker_task
    _worker_task = None


async def flush_traces() -> int:
    """Drain all currently queued traces to the database (useful in tests)."""
    flushed = 0
    while not _trace_queue.empty():
        payload = _trace_queue.get_nowait()
        try:
            await _persist_trace(payload)
            flushed += 1
        finally:
            _trace_queue.task_done()
    return flushed


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = math.ceil((pct / 100.0) * len(sorted_values)) - 1
    idx = max(0, min(idx, len(sorted_values) - 1))
    return round(sorted_values[idx], 3)


async def get_dashboard_metrics(
    db: AsyncSession, *, team_id: uuid.UUID | None = None
) -> dict[str, object]:
    """Compute observability dashboard metrics including real-call quota usage."""
    stmt = select(TraceEvent)
    if team_id is not None:
        stmt = stmt.where(TraceEvent.team_id == team_id)
    events = list((await db.execute(stmt)).scalars().all())

    latencies = sorted(e.latency_ms for e in events)
    total = len(events)
    errors = sum(1 for e in events if e.status != "success")
    cache_hits = sum(1 for e in events if e.cache_hit)

    spend_by_team: dict[str, float] = {}
    token_usage_by_team: dict[str, int] = {}
    provider_distribution: dict[str, int] = {}

    for e in events:
        tid = str(e.team_id)
        spend_by_team[tid] = round(spend_by_team.get(tid, 0.0) + e.estimated_cost_inr, 6)
        token_usage_by_team[tid] = (
            token_usage_by_team.get(tid, 0) + e.input_tokens + e.output_tokens
        )
        provider_distribution[e.provider] = provider_distribution.get(e.provider, 0) + 1

    quota = (await db.execute(select(RealProviderQuota).limit(1))).scalar_one_or_none()
    real_calls_used = quota.used_attempts if quota else 0
    real_calls_max = quota.max_attempts if quota else 3
    real_calls_remaining = max(0, real_calls_max - real_calls_used)

    return {
        "total_requests": total,
        "p50_latency_ms": _percentile(latencies, 50.0),
        "p95_latency_ms": _percentile(latencies, 95.0),
        "error_rate": round(errors / total, 4) if total else 0.0,
        "cache_hit_rate": round(cache_hits / total, 4) if total else 0.0,
        "spend_by_team": spend_by_team,
        "token_usage_by_team": token_usage_by_team,
        "provider_distribution": provider_distribution,
        "real_calls_used": real_calls_used,
        "real_calls_remaining": real_calls_remaining,
    }


async def list_traces(db: AsyncSession, *, team_id: uuid.UUID, limit: int = 50) -> list[TraceEvent]:
    """List recent trace events for a team."""
    stmt = (
        select(TraceEvent)
        .where(TraceEvent.team_id == team_id)
        .order_by(TraceEvent.created_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())
