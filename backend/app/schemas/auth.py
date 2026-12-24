"""Authentication and evaluation-token request/response schemas."""

from typing import List, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from ..models.user import DietType
from .user import UserPublic


class RegisterRequest(BaseModel):
    """Payload for `POST /api/auth/register`."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    name: str = Field(..., min_length=1, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    city: str = Field(..., min_length=1, max_length=100)
    address: Optional[str] = Field(
        default=None,
        max_length=500,
        validation_alias=AliasChoices("address", "delivery_address"),
    )
    diet: DietType = Field(default=DietType.VEG)
    allergens: List[str] = Field(default_factory=list)
    budget: Optional[float] = Field(
        default=None,
        gt=0,
        validation_alias=AliasChoices("budget", "default_budget"),
    )
    latitude: Optional[float] = Field(
        default=None,
        ge=-90.0,
        le=90.0,
        validation_alias=AliasChoices("latitude", "delivery_lat", "lat"),
    )
    longitude: Optional[float] = Field(
        default=None,
        ge=-180.0,
        le=180.0,
        validation_alias=AliasChoices("longitude", "delivery_lng", "lng"),
    )

    @field_validator("name", "city")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        """Strip whitespace and reject blank strings."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        """Ensure password is not purely whitespace."""
        if not value.strip():
            raise ValueError("Password cannot be blank.")
        return value

    @field_validator("address")
    @classmethod
    def normalize_address(cls, value: Optional[str]) -> Optional[str]:
        """Trim address and treat empty string as None."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_coordinates_pair(self) -> "RegisterRequest":
        """Require latitude and longitude together when coordinates are supplied."""
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Both latitude and longitude must be provided together.")
        return self


class LoginRequest(BaseModel):
    """Payload for `POST /api/auth/login`."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    """Payload for `POST /api/eval/token`."""

    model_config = ConfigDict(extra="forbid")

    diet: DietType
    allergens: List[str] = Field(default_factory=list)
    city: str = Field(..., min_length=1, max_length=100)
    budget: Optional[float] = Field(default=None, gt=0)

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str) -> str:
        """Strip whitespace and reject blank city."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("city cannot be blank")
        return cleaned


class EvalTokenResponse(BaseModel):
    """Exact AccioJob evaluation token response containing only `token`."""

    model_config = ConfigDict(extra="forbid")

    token: str


class AuthResponse(BaseModel):
    """Response returned on successful registration or login."""

    token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic


class LogoutResponse(BaseModel):
    """Confirmation message returned on logout."""

    message: str = "Successfully logged out."


class ForgotPasswordRequest(BaseModel):
    """Payload for `POST /api/auth/forgot-password`."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    """Non-enumerating confirmation response for password reset initiation."""

    message: str = (
        "If an account exists for that email address, password reset instructions have been prepared."
    )
    preview_reset_token: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    """Payload for `POST /api/auth/reset-password`."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        """Ensure password is not purely whitespace."""
        if not value.strip():
            raise ValueError("Password cannot be blank.")
        return value


class ResetPasswordResponse(BaseModel):
    """Confirmation returned after completing a password reset."""

    message: str = "Your password has been updated. You can now sign in with your new password."
