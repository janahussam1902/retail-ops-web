class DomainError(Exception):
    """Base class for service errors."""

    code = "domain_error"
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    code = "not_found"
    status_code = 404


class ConflictError(DomainError):
    code = "conflict"
    status_code = 409


class ValidationError(DomainError):
    code = "invalid_request"
    status_code = 422


class ForbiddenError(DomainError):
    code = "forbidden"
    status_code = 403


class TooManyAttemptsError(DomainError):
    code = "too_many_attempts"
    status_code = 429


class InsufficientStockError(DomainError):
    code = "insufficient_stock"
    status_code = 409

