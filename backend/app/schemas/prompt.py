import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class PromptCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    content: str = Field(..., min_length=1)
    description: str | None = None
    variables: list[str] = Field(default_factory=list)
    metadata: dict[str, object] = Field(default_factory=dict)
    created_by: str | None = None


class PromptPromoteRequest(BaseModel):
    promoted_by: str = Field(..., min_length=1, max_length=128)


class PromptVersionResponse(BaseModel):
    id: int
    version: int
    content: str
    variables: list[str]
    metadata: dict[str, object]
    is_active: bool
    created_by: str | None
    promoted_by: str | None
    promoted_at: datetime | None
    created_at: datetime


class PromptTemplateResponse(BaseModel):
    id: int
    team_id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    active_version: int | None = None
