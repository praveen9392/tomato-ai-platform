import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class EvalDatasetItem(BaseModel):
    input: str = Field(..., min_length=1)
    expected: str = Field(..., min_length=1)


class EvalDatasetCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None
    items: list[EvalDatasetItem] = Field(..., min_length=1)


class EvalDatasetResponse(BaseModel):
    id: int
    team_id: uuid.UUID
    name: str
    description: str | None
    items: list[EvalDatasetItem]
    created_at: datetime


class EvalRunCreateRequest(BaseModel):
    dataset_id: int
    prompt_name: str = Field(..., min_length=1, max_length=128)
    version_a: int = Field(..., ge=1)
    version_b: int = Field(..., ge=1)
    model_a: str = Field(default="mock-fast", min_length=1)
    model_b: str = Field(default="mock-strong", min_length=1)


class EvalConfigMetrics(BaseModel):
    version: int
    model: str
    accuracy: float
    avg_latency_ms: float
    estimated_cost_inr: float
    passed: int
    total: int


class EvalRunResponse(BaseModel):
    id: int
    team_id: uuid.UUID
    dataset_id: int
    prompt_name: str
    version_a: int
    version_b: int
    model_a: str
    model_b: str
    status: str
    results: dict[str, object]
    created_at: datetime
