"""Authentication routes: register, login, and logout."""

from fastapi import APIRouter, Depends, status

from ..schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
)
from ..services.auth_service import AuthService, AuthenticatedContext
from .dependencies import get_auth_context, get_auth_service

router = APIRouter(prefix="/api/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    payload: RegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    """Register a new user account and return a JWT bearer token."""
    return auth_service.register(payload)


@router.post("/login", response_model=AuthResponse)
def login_user(
    payload: LoginRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    """Authenticate an existing user and return a JWT bearer token."""
    return auth_service.login(payload)


@router.post("/logout", response_model=LogoutResponse)
def logout_user(
    context: AuthenticatedContext = Depends(get_auth_context),
    auth_service: AuthService = Depends(get_auth_service),
) -> LogoutResponse:
    """Revoke the active bearer token."""
    return auth_service.logout(context)


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> ForgotPasswordResponse:
    """Prepare a time-limited password reset token without leaking email existence."""
    return auth_service.request_password_reset(payload)


@router.post("/reset-password", response_model=ResetPasswordResponse)
def reset_password(
    payload: ResetPasswordRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> ResetPasswordResponse:
    """Verify a valid reset token and rotate the user's password."""
    return auth_service.reset_password(payload)
