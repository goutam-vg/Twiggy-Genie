"""Authentication, user profile, and evaluation-token service."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid

from pymongo.errors import DuplicateKeyError

from ..core.config import Settings
from ..core.exceptions import (
    ConfirmationError,
    DuplicateEmailError,
    ForbiddenAccessError,
    InactiveUserError,
    InvalidCredentialsError,
    RevokedTokenError,
)
from ..core.security import (
    TokenPayload,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from ..models import FoodMode, TokenRevocationDocument, UserDocument, UserProfile
from ..repositories import TokenRevocationRepository, UserRepository
from ..schemas import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    FoodModeUpdateRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutResponse,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
    UserPublic,
)


@dataclass(frozen=True)
class AuthenticatedContext:
    """Verified user document and validated JWT payload for the current request."""

    user: UserDocument
    token_payload: TokenPayload


class AuthService:
    """Authoritative authentication and profile logic shared by REST and MCP layers."""

    def __init__(
        self,
        *,
        user_repo: UserRepository,
        revocation_repo: TokenRevocationRepository,
        settings: Settings,
    ) -> None:
        self._user_repo = user_repo
        self._revocation_repo = revocation_repo
        self._settings = settings

    def register(self, req: RegisterRequest) -> AuthResponse:
        """Create a new registered user with securely hashed password and issue JWT."""
        normalized_email = str(req.email).strip().lower()
        if self._user_repo.get_by_email(normalized_email) is not None:
            raise DuplicateEmailError()

        has_coords = req.latitude is not None and req.longitude is not None
        profile = UserProfile(
            city=req.city,
            delivery_address=req.address,
            delivery_lat=req.latitude,
            delivery_lng=req.longitude,
            has_exact_coordinates=has_coords,
            diet=req.diet,
            allergens=req.allergens,
            default_budget=req.budget,
        )
        user = UserDocument(
            id=f"usr_{uuid.uuid4().hex}",
            email=normalized_email,
            password_hash=hash_password(req.password),
            name=req.name,
            role="user",
            profile=profile,
            is_active=True,
        )
        try:
            self._user_repo.create(user)
        except DuplicateKeyError as exc:
            raise DuplicateEmailError() from exc

        token, _ = create_access_token(
            user_id=user.id,
            role=user.role,
            settings=self._settings,
        )
        return AuthResponse(
            token=token,
            expires_in=self._settings.access_token_expire_minutes * 60,
            user=UserPublic.from_user_doc(user),
        )

    def login(self, req: LoginRequest) -> AuthResponse:
        """Verify credentials and issue a signed JWT bearer token."""
        user = self._user_repo.get_by_email(str(req.email))
        if user is None or not user.is_active:
            raise InvalidCredentialsError()
        if not verify_password(req.password, user.password_hash):
            raise InvalidCredentialsError()

        token, _ = create_access_token(
            user_id=user.id,
            role=user.role,
            settings=self._settings,
        )
        return AuthResponse(
            token=token,
            expires_in=self._settings.access_token_expire_minutes * 60,
            user=UserPublic.from_user_doc(user),
        )

    def create_eval_token(self, req: EvalTokenRequest) -> EvalTokenResponse:
        """Create an isolated evaluation user and issue a genuine bearer token."""
        user_id = f"eval_{uuid.uuid4().hex}"
        profile = UserProfile(
            city=req.city,
            delivery_address=None,
            delivery_lat=None,
            delivery_lng=None,
            has_exact_coordinates=False,
            diet=req.diet,
            allergens=req.allergens,
            default_budget=req.budget,
        )
        user = UserDocument(
            id=user_id,
            email=f"{user_id}@eval.twiggy.app",
            password_hash=hash_password(secrets.token_urlsafe(24)),
            name=f"Eval User {user_id[:10]}",
            role="eval",
            profile=profile,
            is_active=True,
        )
        self._user_repo.create(user)

        token, _ = create_access_token(
            user_id=user.id,
            role=user.role,
            settings=self._settings,
            expires_minutes=self._settings.eval_token_expire_minutes,
        )
        return EvalTokenResponse(token=token)

    def authenticate_token(self, token: str) -> AuthenticatedContext:
        """Validate bearer JWT signature, expiry, revocation status, and user record."""
        payload = decode_access_token(token, self._settings)
        if self._revocation_repo.is_revoked(payload.jti):
            raise RevokedTokenError()

        user = self._user_repo.get_by_id(payload.sub)
        if user is None or not user.is_active:
            raise InactiveUserError()

        return AuthenticatedContext(user=user, token_payload=payload)

    def logout(self, context: AuthenticatedContext) -> LogoutResponse:
        """Revoke the current bearer token JTI so it can no longer be used."""
        revocation = TokenRevocationDocument(
            jti=context.token_payload.jti,
            user_id=context.user.id,
            expires_at=context.token_payload.exp,
        )
        self._revocation_repo.revoke(revocation)
        return LogoutResponse()

    def update_profile(
        self,
        user: UserDocument,
        req: ProfileUpdateRequest,
    ) -> UserPublic:
        """Update only the authenticated user's profile fields."""
        if req.user_id is not None and req.user_id != user.id:
            raise ForbiddenAccessError("Cannot access or modify another user's profile.")

        fields_set = req.model_fields_set
        if "city" in fields_set and req.city is None:
            raise ValueError("city cannot be null.")
        if "diet" in fields_set and req.diet is None:
            raise ValueError("diet cannot be null.")
        if "allergens" in fields_set and req.allergens is None:
            raise ValueError("allergens cannot be null.")

        new_lat = req.latitude if "latitude" in fields_set else user.profile.delivery_lat
        new_lng = req.longitude if "longitude" in fields_set else user.profile.delivery_lng
        if (new_lat is None) != (new_lng is None):
            raise ValueError("Both latitude and longitude must be provided or cleared together.")

        new_diet = (
            req.diet if "diet" in fields_set and req.diet is not None else user.profile.diet
        )
        if "active_food_mode" in fields_set:
            new_food_mode = req.active_food_mode
        elif "diet" in fields_set:
            # Updating the saved default preference clears temporary mode overrides unless explicitly passed.
            new_food_mode = None
        else:
            new_food_mode = user.profile.active_food_mode

        updated_profile = UserProfile(
            city=req.city if "city" in fields_set and req.city is not None else user.profile.city,
            delivery_address=(
                req.address if "address" in fields_set else user.profile.delivery_address
            ),
            delivery_lat=new_lat,
            delivery_lng=new_lng,
            has_exact_coordinates=new_lat is not None and new_lng is not None,
            diet=new_diet,
            active_food_mode=new_food_mode,
            allergens=(
                req.allergens
                if "allergens" in fields_set and req.allergens is not None
                else user.profile.allergens
            ),
            default_budget=(
                req.budget if "budget" in fields_set else user.profile.default_budget
            ),
        )
        updated_user = self._user_repo.update_profile(user.id, updated_profile)
        if updated_user is None:
            raise InactiveUserError()
        return UserPublic.from_user_doc(updated_user)

    def set_food_mode(
        self,
        user: UserDocument,
        req: FoodModeUpdateRequest,
    ) -> UserPublic:
        """Switch active food mode while preserving saved default diet and allergen restrictions."""
        updated_profile = user.profile.model_copy(
            update={"active_food_mode": req.food_mode}
        )
        updated_user = self._user_repo.update_profile(user.id, updated_profile)
        if updated_user is None:
            raise InactiveUserError()
        return UserPublic.from_user_doc(updated_user)

    def request_password_reset(self, req: ForgotPasswordRequest) -> ForgotPasswordResponse:
        """Issue an expiring single-use hashed password-reset token without user enumeration."""
        user = self._user_repo.get_by_email(str(req.email))
        preview_token: str | None = None
        if user is not None and user.is_active and user.role != "eval":
            raw_token = secrets.token_urlsafe(32)
            reset_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
            expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
            self._user_repo.set_password_reset(
                user.id,
                reset_hash=reset_hash,
                expires_at=expires_at,
            )
            if self._settings.app_env.lower() != "production":
                preview_token = raw_token
        return ForgotPasswordResponse(preview_reset_token=preview_token)

    def reset_password(self, req: ResetPasswordRequest) -> ResetPasswordResponse:
        """Verify an unexpired reset token once, update Argon2id password hash, and clear token."""
        reset_hash = hashlib.sha256(req.token.strip().encode("utf-8")).hexdigest()
        updated = self._user_repo.consume_password_reset(
            reset_hash=reset_hash,
            new_password_hash=hash_password(req.new_password),
            now=datetime.now(timezone.utc),
        )
        if updated is None:
            raise ConfirmationError("This password reset link is invalid or has expired.")
        return ResetPasswordResponse()
