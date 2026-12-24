"""Pydantic API schemas for restaurants, menus, ETA, carts, and orders."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from ..models import CartItem, DishDocument, FoodMode, OrderItem, OrderStatus, OrderStatusEvent, RestaurantDocument


class ETAEstimate(BaseModel):
    """Detailed delivery ETA breakdown including estimate assumptions."""

    model_config = ConfigDict(extra="forbid")

    eta_minutes: int = Field(..., ge=1)
    prep_minutes: int = Field(..., ge=0)
    travel_minutes: float = Field(..., ge=0.0)
    distance_km: float = Field(..., ge=0.0)
    speed_kmph: float = Field(..., gt=0.0)
    delivery_lat: float
    delivery_lng: float
    is_estimate: bool
    assumption: str


class RestaurantSummary(BaseModel):
    """Restaurant search result enriched with ETA and matching dish statistics."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    estimated_eta_minutes: int
    eta_range_minutes: List[int]
    eta_is_estimate: bool
    eta_assumption: str
    distance_km: float
    eligible_dish_count: int
    min_eligible_price: Optional[int] = None


class RestaurantDetailResponse(BaseModel):
    """Full restaurant detail payload returned by `GET /api/restaurants/{restaurant_id}`."""

    model_config = ConfigDict(extra="forbid")

    restaurant: RestaurantDocument
    eta: ETAEstimate
    eligible_dish_count: int
    total_dish_count: int


class RestaurantSearchResponse(BaseModel):
    """Paginated restaurant search results."""

    model_config = ConfigDict(extra="forbid")

    total: int
    restaurants: List[RestaurantSummary]


class DiscoveredDishItem(BaseModel):
    """Food-first dish card item combining catalog dish fields, ETA, and restaurant context."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: List[str]
    prep_minutes: int
    rating: float
    eligible: bool = True
    eta_minutes: int
    eta_is_estimate: bool
    distance_km: float
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    restaurant_cuisine: str
    restaurant_rating: float
    restaurant_is_open: bool
    restaurant_price_band: int
    image_key: str


class DishDiscoveryResponse(BaseModel):
    """Food-first discovery response returning matching dishes and secondary restaurant matches."""

    model_config = ConfigDict(extra="forbid")

    total: int
    applied_food_mode: str
    saved_default_diet: str
    applied_allergens: List[str]
    dishes: List[DiscoveredDishItem]
    matching_restaurants: List[RestaurantSummary] = Field(default_factory=list)


class SearchSuggestionItem(BaseModel):
    """Autocomplete suggestion derived strictly from real database dishes, cuisines, or restaurants."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["dish", "cuisine", "restaurant"]
    label: str
    subtitle: Optional[str] = None
    restaurant_id: Optional[str] = None


class CatalogSuggestionsResponse(BaseModel):
    """Live catalog search suggestions."""

    model_config = ConfigDict(extra="forbid")

    suggestions: List[SearchSuggestionItem] = Field(default_factory=list)


class MenuDishItem(BaseModel):
    """Menu dish enriched with dietary eligibility and dish-level ETA."""

    model_config = ConfigDict(extra="forbid")

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: List[str]
    price: int
    prep_minutes: int
    rating: float
    eligible: bool
    ineligibility_reasons: List[str] = Field(default_factory=list)
    eta_minutes: int
    eta_is_estimate: bool

    @classmethod
    def from_dish(
        cls,
        dish: DishDocument,
        *,
        eligible: bool,
        ineligibility_reasons: List[str],
        eta_minutes: int,
        eta_is_estimate: bool,
    ) -> "MenuDishItem":
        """Construct an annotated menu dish item from a `DishDocument`."""
        return cls(
            id=dish.id,
            restaurant_id=dish.restaurant_id,
            name=dish.name,
            veg_type=dish.veg_type.value,
            jain_friendly=dish.jain_friendly,
            spice_level=dish.spice_level,
            allergens=dish.allergens,
            price=dish.price,
            prep_minutes=dish.prep_minutes,
            rating=dish.rating,
            eligible=eligible,
            ineligibility_reasons=ineligibility_reasons,
            eta_minutes=eta_minutes,
            eta_is_estimate=eta_is_estimate,
        )


class MenuResponse(BaseModel):
    """Complete menu response returned by `GET /api/restaurants/{restaurant_id}/menu`."""

    model_config = ConfigDict(extra="forbid")

    restaurant: RestaurantDocument
    eta_assumption: str
    eta_is_estimate: bool
    travel_minutes: float
    distance_km: float
    total_dishes: int
    eligible_dishes: int
    dishes: List[MenuDishItem]


class AddCartItemRequest(BaseModel):
    """Payload for `POST /api/cart/items`."""

    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(..., pattern=r"^D\d{4}$")
    quantity: int = Field(default=1, ge=1, le=50)
    clear_existing: bool = Field(default=False)


class UpdateCartItemRequest(BaseModel):
    """Payload for `PATCH /api/cart/items/{dish_id}`."""

    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(..., ge=1, le=50)


class CartResponse(BaseModel):
    """Authenticated user's cart with server-calculated totals and ETA."""

    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    restaurant_id: Optional[str] = None
    restaurant_name: Optional[str] = None
    items: List[CartItem] = Field(default_factory=list)
    version: int
    subtotal: int
    item_count: int
    estimated_prep_minutes: int
    eta: Optional[ETAEstimate] = None
    is_valid: bool = True
    validation_errors: List[str] = Field(default_factory=list)
    updated_at: datetime


class OrderPreviewResponse(BaseModel):
    """Validated order preview containing a cryptographically random confirmation ID."""

    model_config = ConfigDict(extra="forbid")

    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    city: str
    items: List[CartItem]
    subtotal: int
    total: int
    cart_version: int
    requires_high_value_approval: bool
    high_value_approved: bool = False
    delivery_address: str
    eta: ETAEstimate
    expires_at: datetime


class HighValueApprovalRequest(BaseModel):
    """Payload to explicitly approve an order above ₹2,000."""

    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(..., min_length=16)


class PlaceOrderRequest(BaseModel):
    """Payload for `POST /api/orders` requiring a valid confirmation ID."""

    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(..., min_length=16)


class CancelOrderRequest(BaseModel):
    """Optional cancellation reason for `POST /api/orders/{order_id}/cancel`."""

    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=300)


class OrderResponse(BaseModel):
    """Public order representation returned by order endpoints."""

    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str
    city: str
    items: List[OrderItem]
    subtotal: int
    total: int
    status: OrderStatus
    status_history: List[OrderStatusEvent]
    delivery_address: str
    delivery_lat: float
    delivery_lng: float
    eta_minutes: int
    eta_is_estimate: bool
    cart_version: int
    high_value_approved: bool
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_order_doc(cls, doc) -> "OrderResponse":
        """Build public order response omitting internal `confirmation_hash`."""
        return cls(
            id=doc.id,
            user_id=doc.user_id,
            restaurant_id=doc.restaurant_id,
            restaurant_name=doc.restaurant_name,
            city=doc.city,
            items=doc.items,
            subtotal=doc.subtotal,
            total=doc.total,
            status=doc.status,
            status_history=doc.status_history,
            delivery_address=doc.delivery_address,
            delivery_lat=doc.delivery_lat,
            delivery_lng=doc.delivery_lng,
            eta_minutes=doc.eta_minutes,
            eta_is_estimate=doc.eta_is_estimate,
            cart_version=doc.cart_version,
            high_value_approved=doc.high_value_approved,
            cancelled_at=doc.cancelled_at,
            cancellation_reason=doc.cancellation_reason,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        )


class OrderListResponse(BaseModel):
    """List of orders belonging to the authenticated user."""

    model_config = ConfigDict(extra="forbid")

    orders: List[OrderResponse]
