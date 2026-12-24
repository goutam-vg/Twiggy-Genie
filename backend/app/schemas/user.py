"""User profile request and public response schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from ..models.user import DietType, FoodMode, UserDocument, UserProfile


class ProfileUpdateRequest(BaseModel):
    """Partial update payload for `PATCH /api/me`."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    city: Optional[str] = Field(default=None, min_length=1, max_length=100)
    address: Optional[str] = Field(
        default=None,
        max_length=500,
        validation_alias=AliasChoices("address", "delivery_address"),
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
    diet: Optional[DietType] = Field(default=None)
    active_food_mode: Optional[FoodMode] = Field(default=None)
    allergens: Optional[List[str]] = Field(default=None)
    budget: Optional[float] = Field(
        default=None,
        gt=0,
        validation_alias=AliasChoices("budget", "default_budget"),
    )
    # Optional caller-supplied user_id is inspected solely to reject cross-user attempts (403).
    user_id: Optional[str] = Field(default=None)

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: Optional[str]) -> Optional[str]:
        """Strip whitespace when city is provided."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("city cannot be blank")
        return cleaned

    @field_validator("address")
    @classmethod
    def normalize_address(cls, value: Optional[str]) -> Optional[str]:
        """Trim address and treat blank string as None."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class FoodModeUpdateRequest(BaseModel):
    """Explicit authenticated request to switch active food mode (`all`, `veg`, `nonveg`, `egg`, `jain`, or null)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    food_mode: Optional[FoodMode] = Field(
        default=None,
        validation_alias=AliasChoices("food_mode", "mode"),
    )


class UserPublic(BaseModel):
    """Public user representation omitting password_hash and internal secrets."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    email: str
    role: str
    is_active: bool
    profile: UserProfile
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_user_doc(cls, user: UserDocument) -> "UserPublic":
        """Build a safe public response model from a `UserDocument`."""
        return cls(
            id=user.id,
            name=user.name,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            profile=user.profile,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )
