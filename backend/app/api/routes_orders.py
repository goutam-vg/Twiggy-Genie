"""Order preview, placement, listing, tracking, and cancellation routes."""

from typing import Optional

from fastapi import APIRouter, Body, Depends, Query, status

from ..core.exceptions import ForbiddenAccessError
from ..models import OrderStatus, UserDocument
from ..schemas.commerce import (
    CancelOrderRequest,
    HighValueApprovalRequest,
    OrderListResponse,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)
from ..services import OrderService
from .dependencies import get_current_user, get_order_service

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(
    current_user: UserDocument = Depends(get_current_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderPreviewResponse:
    """Validate cart and issue a hashed single-use confirmation ID."""
    return order_service.preview_order(current_user)


@router.post("/confirmations/approve")
def approve_high_value_order(
    payload: HighValueApprovalRequest,
    current_user: UserDocument = Depends(get_current_user),
    order_service: OrderService = Depends(get_order_service),
) -> dict[str, bool]:
    """Record explicit user approval for an order confirmation exceeding ₹2,000."""
    approved = order_service.approve_high_value(current_user, payload.confirmation_id)
    return {
        "approved": approved.high_value_approved,
        "requires_high_value_approval": approved.requires_high_value_approval,
    }


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: PlaceOrderRequest,
    current_user: UserDocument = Depends(get_current_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """Place an order by atomically consuming a valid confirmation ID."""
    return order_service.place_order(current_user, payload.confirmation_id)


@router.get("", response_model=OrderListResponse)
def list_orders(
    order_status: Optional[OrderStatus] = Query(default=None, alias="status"),
    user_id: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: UserDocument = Depends(get_current_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderListResponse:
    """List orders belonging to the authenticated user."""
    if user_id is not None and user_id != current_user.id:
        raise ForbiddenAccessError("Cannot access another user's orders.")
    return order_service.list_orders(current_user, status=order_status, limit=limit)


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    current_user: UserDocument = Depends(get_current_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """Track a single order owned by the authenticated user."""
    return order_service.get_order(current_user, order_id)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: str,
    payload: Optional[CancelOrderRequest] = Body(default=None),
    current_user: UserDocument = Depends(get_current_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """Cancel a user-owned order before it reaches OUT_FOR_DELIVERY."""
    reason = payload.reason if payload is not None else None
    return order_service.cancel_order(current_user, order_id, reason=reason)
