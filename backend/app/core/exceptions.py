class AppBaseException(Exception):
    """Base class for all centralized application exceptions."""

    code: str = "app_error"

    def __init__(self, message: str, status_code: int = 400) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class AuthenticationError(AppBaseException):
    """Raised when an API key is missing, invalid, or inactive."""

    code = "authentication_error"

    def __init__(self, message: str = "Invalid or inactive API key") -> None:
        super().__init__(message=message, status_code=401)


class PolicyViolationError(AppBaseException):
    """Raised when a request violates team policies such as blocked topics."""

    code = "policy_violation"

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=403)


class RateLimitOrBudgetError(AppBaseException):
    """Raised when a team exceeds its RPM or budget limit."""

    code = "rate_limit_exceeded"

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=429)


class ProviderError(AppBaseException):
    """Raised when an upstream LLM provider fails or times out."""

    code = "provider_error"

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message=message, status_code=status_code)


class NoAvailableProviderError(AppBaseException):
    """Raised when all candidate providers fail or are unavailable."""

    code = "no_available_provider"

    def __init__(self, message: str = "All LLM providers failed") -> None:
        super().__init__(message=message, status_code=503)


class OutputValidationError(AppBaseException):
    """Raised when structured LLM output fails JSON-schema validation after repair."""

    code = "output_validation_error"

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=422)


class NotFoundError(AppBaseException):
    """Raised when a requested resource does not exist."""

    code = "not_found"

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=404)


class ValidationError(AppBaseException):
    """Raised when a domain validation rule is violated."""

    code = "validation_error"

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=422)
