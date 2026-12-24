"""Dish document model preserving official dataset schema."""

from enum import Enum
from typing import List

from pydantic import BaseModel, ConfigDict, Field, field_validator


class VegType(str, Enum):
    """Official dataset `veg_type` classification."""

    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


class DishDocument(BaseModel):
    """MongoDB document schema for the `dishes` collection.

    Preserves all 10 fields from `dishes.json`, including `spice_level=0` records
    and unique `D0001`-`D3000` IDs.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., pattern=r"^D\d{4}$")
    restaurant_id: str = Field(..., pattern=r"^R\d{3}$")
    name: str = Field(..., min_length=1)
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(..., ge=0, le=5)
    allergens: List[str] = Field(default_factory=list)
    price: int = Field(..., gt=0)
    prep_minutes: int = Field(..., gt=0)
    rating: float = Field(..., ge=0.0, le=5.0)

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: List[str]) -> List[str]:
        """Normalize allergen identifiers to trimmed lowercase strings."""
        return [v.strip().lower() for v in values if v and v.strip()]
