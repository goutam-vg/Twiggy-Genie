"""Order and order-lifecycle models for the `orders` collection."""

from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from .dish import VegType


class OrderStatus(str, Enum):
    """Supported order lifecycle states."""

    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class OrderItem(BaseModel):
    """Immutable dish snapshot stored on a placed order."""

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


class OrderStatusEvent(BaseModel):
    """Timestamped lifecycle state transition entry."""

    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    note: Optional[str] = Field(default=None, max_length=300)


class OrderDocument(BaseModel):
    """MongoDB document schema for the `orders` collection."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    restaurant_id: str = Field(..., pattern=r"^R\d{3}$")
    restaurant_name: str = Field(..., min_length=1)
    city: str = Field(..., min_length=1)
    items: List[OrderItem] = Field(..., min_length=1)
    subtotal: int = Field(..., gt=0)
    total: int = Field(..., gt=0)
    status: OrderStatus = Field(default=OrderStatus.PLACED)
    status_history: List[OrderStatusEvent] = Field(default_factory=list)
    delivery_address: str = Field(..., min_length=1)
    delivery_lat: float = Field(..., ge=-90.0, le=90.0)
    delivery_lng: float = Field(..., ge=-180.0, le=180.0)
    eta_minutes: int = Field(..., gt=0)
    eta_is_estimate: bool = Field(default=False)
    confirmation_hash: str = Field(..., min_length=32)
    cart_version: int = Field(..., ge=1)
    high_value_approved: bool = Field(default=False)
    cancelled_at: Optional[datetime] = Field(default=None)
    cancellation_reason: Optional[str] = Field(default=None, max_length=300)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
