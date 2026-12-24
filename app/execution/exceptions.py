class ExecutionError(Exception):
    """Base exception for order sizing and execution errors."""


class ExecutionAuthorizationError(ExecutionError):
    """Raised when trading is disabled, non-demo, or lacks explicit authorization."""


class ExecutionValidationError(ExecutionError):
    """Raised when order geometry, volume, or broker pre-checks fail."""
