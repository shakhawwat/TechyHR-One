class ApplicationError(Exception):
    """Base exception for expected application errors."""


class ResourceNotFoundError(ApplicationError):
    """Raised when a requested resource does not exist."""


class ResourceConflictError(ApplicationError):
    """Raised when a resource conflicts with existing data."""


class BusinessRuleError(ApplicationError):
    """Raised when a business rule prevents an operation."""


class DraftValidationError(ApplicationError):
    """Raised when a draft fails safety validation."""
    
    def __init__(self, message: str, errors: list[dict[str, str]]):
        super().__init__(message)
        self.errors = errors
