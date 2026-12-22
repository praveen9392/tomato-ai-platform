from pydantic import BaseModel, Field


class EvalTeamCreateRequest(BaseModel):
    """Optional configuration for creating an evaluation team."""

    rpm: int = Field(default=60, ge=1)
    budget_inr: float = Field(default=5000.0, ge=0.0)
    blocked_topics: list[str] = Field(default_factory=list)


class EvalTeamCreateResponse(BaseModel):
    """Response containing the generated team API key."""

    api_key: str


class EvalProvidersResponse(BaseModel):
    """Response listing available provider names."""

    providers: list[str]
