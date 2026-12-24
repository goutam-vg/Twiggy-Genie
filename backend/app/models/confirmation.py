"""Order confirmation security model for the `order_confirmations` collection."""

from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from .cart import CartItem


class OrderConfirmationDocument(BaseModel):
    """Hashed, single-use order confirmation record with cart version binding."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    confirmation_hash: str = Field(..., min_length=64, max_length=128)
    user_id: str = Field(..., min_length=1)
    cart_id: str = Field(..., min_length=1)
    cart_version: int = Field(..., ge=1)
    restaurant_id: str = Field(..., pattern=r"^R\d{3}$")
    cart_snapshot: List[CartItem] = Field(..., min_length=1)
    subtotal: int = Field(..., gt=0)
    requires_high_value_approval: bool = Field(default=False)
    high_value_approved: bool = Field(default=False)
    high_value_approved_at: Optional[datetime] = Field(default=None)
    consumed: bool = Field(default=False)
    consumed_at: Optional[datetime] = Field(default=None)
    order_id: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
