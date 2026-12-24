"""Restaurant document model preserving official dataset schema."""

from pydantic import BaseModel, ConfigDict, Field


class RestaurantDocument(BaseModel):
    """MongoDB document schema for the `restaurants` collection.

    Preserves the exact 11 fields from `restaurants.json` without modifying
    original IDs or descriptions.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., pattern=r"^R\d{3}$")
    name: str = Field(..., min_length=1)
    city: str = Field(..., min_length=1)
    cuisine: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    rating: float = Field(..., ge=0.0, le=5.0)
    open_hours: str = Field(..., min_length=1)
    is_open: bool
    price_band: int = Field(..., ge=1, le=4)
