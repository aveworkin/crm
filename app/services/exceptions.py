class UserAlreadyExists(Exception):
    """Raised when a user with the given email already exists."""


class InvalidCredentials(Exception):
    """Raised when login credentials are invalid."""


class InvalidRefreshToken(Exception):
    """Raised when a refresh token is invalid or expired."""


class RefreshTokenReuseDetected(InvalidRefreshToken):
    """Raised when a revoked refresh token is reused."""


class ClientNotFound(Exception):
    """Raised when a client does not exist or is not owned by the user."""


class DealNotFound(Exception):
    """Raised when a deal does not exist or is not owned by the user."""


class TaskNotFound(Exception):
    """Raised when a task does not exist or is not owned by the user."""


class TaskValidationError(Exception):
    """Raised when task relationships or scheduling are invalid."""


class NotificationNotFound(Exception):
    pass
