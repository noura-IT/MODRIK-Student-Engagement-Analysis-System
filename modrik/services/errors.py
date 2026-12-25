class ServiceError(Exception):
    """Base class for errors the API maps to HTTP responses."""
    status_code = 400


class NotFound(ServiceError):
    status_code = 404


class PermissionDenied(ServiceError):
    status_code = 403


class ValidationFailed(ServiceError):
    status_code = 422


class Conflict(ServiceError):
    status_code = 409


class AuthError(ServiceError):
    status_code = 401


class PasswordChangeRequired(ServiceError):
    status_code = 403


class BadRequest(ServiceError):
    status_code = 400


class RateLimited(ServiceError):
    status_code = 429
