"""Shopping cart routes for the authenticated user."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from ..core.exceptions import ForbiddenAccessError
from ..models import UserDocument
from ..schemas.commerce import AddCartItemRequest, CartResponse, UpdateCartItemRequest
from ..services import CartService
from .dependencies import get_cart_service, get_current_user

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def view_cart(
    user_id: Optional[str] = Query(default=None),
    current_user: UserDocument = Depends(get_current_user),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Retrieve the authenticated user's cart."""
    if user_id is not None and user_id != current_user.id:
        raise ForbiddenAccessError("Cannot access another user's cart.")
    return cart_service.get_cart(current_user)


@router.post("/items", response_model=CartResponse)
def add_cart_item(
    payload: AddCartItemRequest,
    current_user: UserDocument = Depends(get_current_user),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Add an eligible dish to the user's cart by unique `dish_id`."""
    return cart_service.add_item(current_user, payload)


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: UserDocument = Depends(get_current_user),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Update quantity of an item in the user's cart."""
    return cart_service.update_item_quantity(current_user, dish_id, payload.quantity)


@router.delete("/items/{dish_id}", response_model=CartResponse)
def delete_cart_item(
    dish_id: str,
    current_user: UserDocument = Depends(get_current_user),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Remove a specific dish from the user's cart."""
    return cart_service.remove_item(current_user, dish_id)


@router.delete("", response_model=CartResponse)
def clear_cart(
    current_user: UserDocument = Depends(get_current_user),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Clear all items from the authenticated user's cart."""
    return cart_service.clear_cart(current_user)
