import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.core.config import settings
from app.core.exceptions import ProviderError

T = TypeVar("T")


class CircuitBreaker:
    """In-memory circuit breaker using configurable state codes."""

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_seconds: float = 30.0,
        *,
        closed_state: str = "closed",
        open_state: str = "open",
        half_open_state: str = "half_open",
    ) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self.closed_state = closed_state
        self.open_state = open_state
        self.half_open_state = half_open_state
        self.state = closed_state
        self.failure_count = 0
        self.opened_at: float | None = None

    def allow_request(self) -> bool:
        """Return True if a request is permitted in the current state."""
        if self.state == self.closed_state:
            return True
        if self.state == self.open_state:
            if (
                self.opened_at is not None
                and (time.monotonic() - self.opened_at) >= self.recovery_seconds
            ):
                self.state = self.half_open_state
                return True
            return False
        return True

    def record_success(self) -> None:
        """Reset failure count and close the circuit."""
        self.failure_count = 0
        self.opened_at = None
        self.state = self.closed_state

    def record_failure(self) -> None:
        """Increment failure count and open the circuit when threshold is reached."""
        self.failure_count += 1
        if self.failure_count >= self.failure_threshold:
            self.state = self.open_state
            self.opened_at = time.monotonic()


async def retry_async(  # noqa: UP047
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 2,
    base_delay: float = 0.01,
) -> T:
    """Execute an async operation with exponential backoff + jitter for ProviderError.

    Forces max_retries=0 when LLM_MODE == 'real' per the real-provider policy.
    """
    effective_retries = 0 if settings.LLM_MODE == "real" else max_retries
    attempt = 0
    while True:
        try:
            return await operation()
        except ProviderError:
            if attempt >= effective_retries:
                raise
            jitter = random.uniform(0, base_delay * 0.5)
            await asyncio.sleep(base_delay * (2**attempt) + jitter)
            attempt += 1
