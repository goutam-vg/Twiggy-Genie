"""Typed domain exceptions for authentication, authorization, and commerce."""


class AuthError(Exception):
    """Base authentication failure mapped to HTTP 401."""

    default_message = "Authentication failed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.default_message)


class MissingTokenError(AuthError):
    """Raised when the bearer Authorization header is missing or malformed."""

    default_message = "Missing or invalid Authorization bearer token."


class InvalidTokenError(AuthError):
    """Raised when JWT signature, format, or claims are invalid."""

    default_message = "Invalid authentication token."


class TokenExpiredError(AuthError):
    """Raised when a JWT has expired."""

    default_message = "Authentication token has expired."


class RevokedTokenError(AuthError):
    """Raised when a JWT has been revoked via logout."""

    default_message = "Authentication token has been revoked."


class InvalidCredentialsError(AuthError):
    """Raised on wrong email or password during login."""

    default_message = "Invalid email or password."


class InactiveUserError(AuthError):
    """Raised when the token references a missing or inactive user."""

    default_message = "Authenticated user does not exist or is inactive."


class DuplicateEmailError(Exception):
    """Raised when attempting to register with an already-used email."""

    def __init__(self, message: str = "An account with this email already exists.") -> None:
        super().__init__(message)


class ForbiddenAccessError(Exception):
    """Raised when an authenticated user attempts cross-user access."""

    def __init__(self, message: str = "You do not have permission to access this resource.") -> None:
        super().__init__(message)


class NotFoundError(Exception):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Resource not found.") -> None:
        super().__init__(message)


class ConflictError(Exception):
    """Raised on business-rule state conflicts (e.g., closed restaurant, cart conflict, lifecycle)."""

    def __init__(self, message: str = "Operation conflicts with current resource state.") -> None:
        super().__init__(message)


class EligibilityError(Exception):
    """Raised when a dish violates dietary or allergen safety constraints."""

    def __init__(self, message: str = "Dish does not meet dietary or allergen eligibility.") -> None:
        super().__init__(message)


class ConfirmationError(Exception):
    """Raised when an order confirmation token is missing, invalid, expired, or unapproved."""

    def __init__(self, message: str = "Invalid or expired order confirmation.") -> None:
        super().__init__(message)


class LLMProviderError(Exception):
    """Raised when an upstream LLM provider call fails or times out."""

    def __init__(self, message: str = "The AI model provider encountered an error.") -> None:
        super().__init__(message)
