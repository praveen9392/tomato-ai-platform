from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.team import Team
from app.schemas.eval_runner import (
    EvalDatasetCreateRequest,
    EvalDatasetResponse,
    EvalRunCreateRequest,
    EvalRunResponse,
)
from app.services import eval_runner_service
from app.services.authentication import get_current_team

router = APIRouter(prefix="/v1/evals", tags=["Evaluations"])


@router.post("/datasets", response_model=EvalDatasetResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    payload: EvalDatasetCreateRequest,
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> EvalDatasetResponse:
    """Create an evaluation dataset for the authenticated team."""
    ds = await eval_runner_service.create_dataset(
        db,
        team_id=team.id,
        name=payload.name,
        description=payload.description,
        items=[item.model_dump() for item in payload.items],
    )
    return EvalDatasetResponse(
        id=ds.id,
        team_id=ds.team_id,
        name=ds.name,
        description=ds.description,
        items=ds.items,
        created_at=ds.created_at,
    )


@router.get("/datasets", response_model=list[EvalDatasetResponse])
async def list_datasets(
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> list[EvalDatasetResponse]:
    """List evaluation datasets for the authenticated team."""
    datasets = await eval_runner_service.list_datasets(db, team_id=team.id)
    return [
        EvalDatasetResponse(
            id=ds.id,
            team_id=ds.team_id,
            name=ds.name,
            description=ds.description,
            items=ds.items,
            created_at=ds.created_at,
        )
        for ds in datasets
    ]


@router.post("/runs", response_model=EvalRunResponse, status_code=status.HTTP_201_CREATED)
async def create_eval_run(
    payload: EvalRunCreateRequest,
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> EvalRunResponse:
    """Run a prompt-version comparison evaluation in mock mode."""
    run = await eval_runner_service.run_evaluation(
        db,
        team_id=team.id,
        dataset_id=payload.dataset_id,
        prompt_name=payload.prompt_name,
        version_a=payload.version_a,
        version_b=payload.version_b,
        model_a=payload.model_a,
        model_b=payload.model_b,
    )
    return EvalRunResponse(
        id=run.id,
        team_id=run.team_id,
        dataset_id=run.dataset_id,
        prompt_name=run.prompt_name,
        version_a=run.version_a,
        version_b=run.version_b,
        model_a=run.model_a,
        model_b=run.model_b,
        status=run.status,
        results=run.results_json,
        created_at=run.created_at,
    )


@router.get("/runs", response_model=list[EvalRunResponse])
async def list_eval_runs(
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> list[EvalRunResponse]:
    """List evaluation runs for the authenticated team."""
    runs = await eval_runner_service.list_eval_runs(db, team_id=team.id)
    return [
        EvalRunResponse(
            id=r.id,
            team_id=r.team_id,
            dataset_id=r.dataset_id,
            prompt_name=r.prompt_name,
            version_a=r.version_a,
            version_b=r.version_b,
            model_a=r.model_a,
            model_b=r.model_b,
            status=r.status,
            results=r.results_json,
            created_at=r.created_at,
        )
        for r in runs
    ]


@router.get("/runs/{run_id}", response_model=EvalRunResponse)
async def get_eval_run(
    run_id: int,
    team: Team = Depends(get_current_team),
    db: AsyncSession = Depends(get_db),
) -> EvalRunResponse:
    """Get a specific evaluation run report."""
    r = await eval_runner_service.get_eval_run(db, team_id=team.id, run_id=run_id)
    return EvalRunResponse(
        id=r.id,
        team_id=r.team_id,
        dataset_id=r.dataset_id,
        prompt_name=r.prompt_name,
        version_a=r.version_a,
        version_b=r.version_b,
        model_a=r.model_a,
        model_b=r.model_b,
        status=r.status,
        results=r.results_json,
        created_at=r.created_at,
    )
