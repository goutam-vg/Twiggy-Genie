"""User and dietary profile models for the `users` collection."""

from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DietType(str, Enum):
    """Supported user dietary preferences."""

    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class FoodMode(str, Enum):
    """Active food-discovery and ordering mode separate from saved signup preference."""

    ALL = "all"
    VEG = "veg"
    NONVEG = "nonveg"
    EGG = "egg"
    JAIN = "jain"


class UserProfile(BaseModel):
    """Delivery and dietary preferences stored on a user document."""

    model_config = ConfigDict(extra="forbid")

    city: str = Field(..., min_length=1, max_length=100)
    delivery_address: Optional[str] = Field(default=None, max_length=500)
    delivery_lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    delivery_lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    has_exact_coordinates: bool = Field(default=False)
    diet: DietType = Field(default=DietType.VEG)
    active_food_mode: Optional[FoodMode] = Field(default=None)
    allergens: List[str] = Field(default_factory=list)
    default_budget: Optional[float] = Field(default=None, gt=0)

    @field_validator("city")
    @classmethod
    def strip_city(cls, value: str) -> str:
        """Normalize city whitespace."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("city cannot be blank")
        return cleaned

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: List[str]) -> List[str]:
        """Lowercase, trim, and deduplicate allergen names preserving order."""
        seen = set()
        normalized: List[str] = []
        for item in values:
            cleaned = item.strip().lower()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                normalized.append(cleaned)
        return normalized


class UserDocument(BaseModel):
    """MongoDB document schema for the `users` collection."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3, max_length=320)
    password_hash: str = Field(..., min_length=1)
    name: str = Field(default="Twiggy User", min_length=1, max_length=150)
    role: str = Field(default="user")
    profile: UserProfile
    is_active: bool = Field(default=True)
    password_reset_hash: Optional[str] = Field(default=None)
    password_reset_expires_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Normalize user email to lowercase trimmed string."""
        cleaned = value.strip().lower()
        if "@" not in cleaned:
            raise ValueError("Invalid email address")
        return cleaned
