from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr


class FunctionCall(BaseModel):
    """Function call payload inside a tool call."""

    name: str
    arguments: str


class ToolCall(BaseModel):
    """OpenAI-compatible tool call object."""

    id: str
    type: Literal["function"] = "function"
    function: FunctionCall


class ChatMessage(BaseModel):
    """Single message in a chat completion conversation."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    name: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None


class FunctionParameters(BaseModel):
    """JSON Schema parameters for a tool function."""

    type: str = "object"
    properties: dict[str, object] = Field(default_factory=dict)
    required: list[str] = Field(default_factory=list)


class FunctionDefinition(BaseModel):
    """Function definition for tool calling."""

    name: str
    description: str | None = None
    parameters: dict[str, object] = Field(default_factory=dict)


class ToolDefinition(BaseModel):
    """OpenAI-compatible tool definition."""

    type: Literal["function"] = "function"
    function: FunctionDefinition


class ChatCompletionRequest(BaseModel):
    """OpenAI-compatible chat completion request."""

    model: str = "auto"
    messages: list[ChatMessage]
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)
    stream: bool = False
    tools: list[ToolDefinition] | None = None
    tool_choice: str | dict[str, object] | None = None
    response_format: dict[str, object] | None = None


class UsageInfo(BaseModel):
    """Token usage statistics."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatChoice(BaseModel):
    """Single completion choice."""

    index: int = 0
    message: ChatMessage
    finish_reason: str | None = "stop"


class ChatCompletionResponse(BaseModel):
    """OpenAI-compatible chat completion response."""

    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[ChatChoice]
    usage: UsageInfo

    # Internal routing metadata (not serialized in the OpenAI-compatible payload).
    _provider: str | None = PrivateAttr(default=None)
    _cache_hit: bool = PrivateAttr(default=False)
    _fallback_used: bool = PrivateAttr(default=False)
    _retry_count: int = PrivateAttr(default=0)
    _cost_inr: float = PrivateAttr(default=0.0)

    @property
    def provider(self) -> str | None:
        return self._provider

    @property
    def cache_hit(self) -> bool:
        return self._cache_hit

    @property
    def fallback_used(self) -> bool:
        return self._fallback_used

    @property
    def retry_count(self) -> int:
        return self._retry_count

    @property
    def cost_inr(self) -> float:
        return self._cost_inr

    def set_gateway_metadata(
        self,
        *,
        provider: str | None = None,
        cache_hit: bool | None = None,
        fallback_used: bool | None = None,
        retry_count: int | None = None,
        cost_inr: float | None = None,
    ) -> "ChatCompletionResponse":
        """Attach internal routing metadata used for traces and accounting."""
        if provider is not None:
            self._provider = provider
        if cache_hit is not None:
            self._cache_hit = cache_hit
        if fallback_used is not None:
            self._fallback_used = fallback_used
        if retry_count is not None:
            self._retry_count = retry_count
        if cost_inr is not None:
            self._cost_inr = cost_inr
        return self
