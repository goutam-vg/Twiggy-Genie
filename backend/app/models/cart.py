"""Cart document models for the `carts` collection."""

from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from .dish import VegType


class CartItem(BaseModel):
    """Line item stored inside a user's single-restaurant cart."""

    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(..., pattern=r"^D\d{4}$")
    dish_name: str = Field(..., min_length=1)
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(..., ge=0, le=5)
    allergens: List[str] = Field(default_factory=list)
    unit_price: int = Field(..., gt=0)
    quantity: int = Field(..., ge=1)
    line_total: int = Field(..., gt=0)
    prep_minutes: int = Field(..., gt=0)


class CartDocument(BaseModel):
    """MongoDB document schema for the `carts` collection."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    restaurant_id: Optional[str] = Field(default=None)
    restaurant_name: Optional[str] = Field(default=None)
    items: List[CartItem] = Field(default_factory=list)
    version: int = Field(default=1, ge=1)
    subtotal: int = Field(default=0, ge=0)
    item_count: int = Field(default=0, ge=0)
    estimated_prep_minutes: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
