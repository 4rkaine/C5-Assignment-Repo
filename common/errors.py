"""Framework-free domain errors raised by services; mapped to HTTP in common.api."""


class DomainError(Exception):
    status_code = 400
    code = "invalid"

    def __init__(self, message="", code=None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class NotFound(DomainError):
    status_code = 404
    code = "not_found"


class PermissionDenied(DomainError):
    status_code = 403
    code = "permission_denied"


class Conflict(DomainError):
    """Illegal state transition, immutable record, etc."""
    status_code = 409
    code = "conflict"
