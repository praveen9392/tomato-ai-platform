import time
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationError
from app.models.evaluation import EvalDataset, EvalRun
from app.providers.mock import MockProvider
from app.schemas.chat import ChatCompletionRequest, ChatMessage
from app.services import prompt_service

_COST_PER_1K_TOKENS_INR = 0.05


async def create_dataset(
    db: AsyncSession,
    *,
    team_id: uuid.UUID,
    name: str,
    description: str | None,
    items: list[dict[str, str]],
) -> EvalDataset:
    """Create and persist an evaluation dataset scoped to a team."""
    dataset = EvalDataset(
        team_id=team_id,
        name=name,
        description=description,
        items=items,
    )
    db.add(dataset)
    await db.commit()
    await db.refresh(dataset)
    return dataset


async def list_datasets(db: AsyncSession, *, team_id: uuid.UUID) -> list[EvalDataset]:
    """List evaluation datasets for a team."""
    stmt = (
        select(EvalDataset)
        .where(EvalDataset.team_id == team_id)
        .order_by(EvalDataset.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def _evaluate_config(
    provider: MockProvider,
    *,
    prompt_content: str,
    version: int,
    model: str,
    items: list[dict[str, str]],
) -> dict[str, object]:
    """Run a single prompt-version + model configuration against dataset items."""
    passed = 0
    total_latency_ms = 0.0
    total_tokens = 0

    for item in items:
        rendered = prompt_content.replace("{{input}}", item["input"])
        start = time.perf_counter()
        req = ChatCompletionRequest(
            model=model,
            messages=[ChatMessage(role="user", content=rendered)],
        )
        resp = await provider.chat_completion(req)
        elapsed_ms = (time.perf_counter() - start) * 1000
        total_latency_ms += elapsed_ms
        total_tokens += resp.usage.prompt_tokens + resp.usage.completion_tokens

        content = resp.choices[0].message.content or ""
        expected = item["expected"].strip().lower()
        if expected in content.lower():
            passed += 1

    total = len(items)
    accuracy = round(passed / total, 4) if total else 0.0
    avg_latency_ms = round(total_latency_ms / total, 3) if total else 0.0
    estimated_cost_inr = round((total_tokens / 1000.0) * _COST_PER_1K_TOKENS_INR, 6)

    return {
        "version": version,
        "model": model,
        "accuracy": accuracy,
        "avg_latency_ms": avg_latency_ms,
        "estimated_cost_inr": estimated_cost_inr,
        "passed": passed,
        "total": total,
    }


async def run_evaluation(
    db: AsyncSession,
    *,
    team_id: uuid.UUID,
    dataset_id: int,
    prompt_name: str,
    version_a: int,
    version_b: int,
    model_a: str,
    model_b: str,
) -> EvalRun:
    """Compare two prompt versions across two model configs in mock mode only."""
    if settings.LLM_MODE != "mock":
        raise ValidationError(
            "Evaluation runner refuses real mode; set LLM_MODE=mock to run evaluations."
        )

    dataset = (
        await db.execute(
            select(EvalDataset).where(
                EvalDataset.id == dataset_id,
                EvalDataset.team_id == team_id,
            )
        )
    ).scalar_one_or_none()
    if dataset is None:
        raise NotFoundError(f"EvalDataset {dataset_id} not found for team '{team_id}'")

    ver_a = await prompt_service.get_prompt_version(
        db, team_id=team_id, name=prompt_name, version_number=version_a
    )
    ver_b = await prompt_service.get_prompt_version(
        db, team_id=team_id, name=prompt_name, version_number=version_b
    )

    provider_a = MockProvider(name=f"mock-{model_a}")
    provider_b = MockProvider(name=f"mock-{model_b}")
    metrics_a = await _evaluate_config(
        provider_a,
        prompt_content=ver_a.content,
        version=version_a,
        model=model_a,
        items=dataset.items,
    )
    metrics_b = await _evaluate_config(
        provider_b,
        prompt_content=ver_b.content,
        version=version_b,
        model=model_b,
        items=dataset.items,
    )

    results = {
        "mode": "mock",
        "config_a": metrics_a,
        "config_b": metrics_b,
        "accuracy_delta": round(
            float(str(metrics_b["accuracy"])) - float(str(metrics_a["accuracy"])), 4
        ),
    }

    eval_run = EvalRun(
        team_id=team_id,
        dataset_id=dataset_id,
        prompt_name=prompt_name,
        version_a=version_a,
        version_b=version_b,
        model_a=model_a,
        model_b=model_b,
        status="completed",
        results_json=results,
    )
    db.add(eval_run)
    await db.commit()
    await db.refresh(eval_run)
    return eval_run


async def list_eval_runs(db: AsyncSession, *, team_id: uuid.UUID) -> list[EvalRun]:
    """List evaluation runs for a team."""
    stmt = select(EvalRun).where(EvalRun.team_id == team_id).order_by(EvalRun.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def get_eval_run(db: AsyncSession, *, team_id: uuid.UUID, run_id: int) -> EvalRun:
    """Fetch a single evaluation run scoped to a team."""
    run = (
        await db.execute(select(EvalRun).where(EvalRun.id == run_id, EvalRun.team_id == team_id))
    ).scalar_one_or_none()
    if run is None:
        raise NotFoundError(f"EvalRun {run_id} not found for team '{team_id}'")
    return run
