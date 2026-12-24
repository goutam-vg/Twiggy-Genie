"""Authoritative order preview, placement, tracking, and cancellation service."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import List, Optional, Tuple
import uuid

from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from ..core.config import Settings
from ..core.exceptions import (
    ConfirmationError,
    ConflictError,
    EligibilityError,
    ForbiddenAccessError,
    NotFoundError,
)
from ..models import (
    CartItem,
    OrderConfirmationDocument,
    OrderDocument,
    OrderItem,
    OrderStatus,
    OrderStatusEvent,
    RestaurantDocument,
    UserDocument,
)
from ..repositories import (
    CartRepository,
    DishRepository,
    OrderConfirmationRepository,
    OrderRepository,
    RestaurantRepository,
)
from ..schemas.commerce import ETAEstimate, OrderListResponse, OrderPreviewResponse, OrderResponse
from .eligibility_service import EligibilityService
from .eta_service import ETAService

CANCELLABLE_STATUSES = [
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
]


def _hash_confirmation_id(confirmation_id: str) -> str:
    return hashlib.sha256(confirmation_id.strip().encode("utf-8")).hexdigest()


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _supports_transactions(db: Database) -> bool:
    if db.__class__.__module__.startswith("mongomock"):
        return False
    try:
        hello = db.client.admin.command("hello")
        return bool(hello.get("setName") or hello.get("msg") == "isdbgrid")
    except PyMongoError:
        return False


class OrderService:
    """Handles order validation, hashed confirmations, atomic placement, tracking, and cancellation."""

    CONFIRMATION_TTL_MINUTES = 10

    def __init__(
        self,
        *,
        db: Database,
        cart_repo: CartRepository,
        restaurant_repo: RestaurantRepository,
        dish_repo: DishRepository,
        confirmation_repo: OrderConfirmationRepository,
        order_repo: OrderRepository,
        eligibility_service: EligibilityService,
        eta_service: ETAService,
        settings: Settings,
    ) -> None:
        self._db = db
        self._cart_repo = cart_repo
        self._restaurant_repo = restaurant_repo
        self._dish_repo = dish_repo
        self._confirmation_repo = confirmation_repo
        self._order_repo = order_repo
        self._eligibility_service = eligibility_service
        self._eta_service = eta_service
        self._settings = settings

    def _validate_cart_for_checkout(
        self,
        user: UserDocument,
    ) -> Tuple[int, str, RestaurantDocument, List[CartItem], int, ETAEstimate]:
        cart = self._cart_repo.get_by_user_id(user.id)
        if cart is None or not cart.items or not cart.restaurant_id:
            raise ConflictError("Cannot checkout with an empty cart.")

        restaurant = self._restaurant_repo.get_by_id(cart.restaurant_id)
        if restaurant is None:
            raise NotFoundError(f"Restaurant '{cart.restaurant_id}' not found.")
        if not restaurant.is_open:
            raise ConflictError(
                f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders."
            )

        catalog_dishes = {
            d.id: d for d in self._dish_repo.get_by_ids([item.dish_id for item in cart.items])
        }
        verified_items: List[CartItem] = []
        for item in cart.items:
            dish = catalog_dishes.get(item.dish_id)
            if dish is None:
                raise NotFoundError(f"Dish '{item.dish_id}' is no longer available.")
            if dish.restaurant_id != restaurant.id:
                raise ConflictError(
                    f"Dish '{dish.id}' does not belong to cart restaurant '{restaurant.id}'."
                )
            check = self._eligibility_service.check_dish(dish, user.profile)
            if not check.eligible:
                raise EligibilityError(
                    f"Dish '{dish.name}' ({dish.id}) is no longer eligible: {'; '.join(check.reasons)}"
                )
            verified_items.append(
                CartItem(
                    dish_id=dish.id,
                    dish_name=dish.name,
                    veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly,
                    spice_level=dish.spice_level,
                    allergens=dish.allergens,
                    unit_price=dish.price,
                    quantity=item.quantity,
                    line_total=dish.price * item.quantity,
                    prep_minutes=dish.prep_minutes,
                )
            )

        subtotal = sum(i.line_total for i in verified_items)
        prep_minutes = max(i.prep_minutes for i in verified_items)
        eta = self._eta_service.estimate_eta(
            restaurant=restaurant,
            user_profile=user.profile,
            prep_minutes=prep_minutes,
        )
        return cart.version, cart.id, restaurant, verified_items, subtotal, eta

    def _delivery_address_for_user(self, user: UserDocument) -> str:
        if user.profile.delivery_address:
            return user.profile.delivery_address
        return f"{user.profile.city} City Centre (Estimated)"

    def preview_order(self, user: UserDocument) -> OrderPreviewResponse:
        """Validate cart & generate a single-use hashed confirmation ID."""
        cart_version, cart_id, restaurant, verified_items, subtotal, eta = (
            self._validate_cart_for_checkout(user)
        )
        raw_confirmation_id = secrets.token_urlsafe(32)
        conf_hash = _hash_confirmation_id(raw_confirmation_id)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=self.CONFIRMATION_TTL_MINUTES)
        requires_hv = subtotal > self._settings.high_value_approval_threshold_inr

        record = OrderConfirmationDocument(
            id=f"conf_{uuid.uuid4().hex}",
            confirmation_hash=conf_hash,
            user_id=user.id,
            cart_id=cart_id,
            cart_version=cart_version,
            restaurant_id=restaurant.id,
            cart_snapshot=verified_items,
            subtotal=subtotal,
            requires_high_value_approval=requires_hv,
            high_value_approved=False,
            created_at=now,
            expires_at=expires_at,
        )
        self._confirmation_repo.create(record)

        return OrderPreviewResponse(
            confirmation_id=raw_confirmation_id,
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            city=restaurant.city,
            items=verified_items,
            subtotal=subtotal,
            total=subtotal,
            cart_version=cart_version,
            requires_high_value_approval=requires_hv,
            high_value_approved=False,
            delivery_address=self._delivery_address_for_user(user),
            eta=eta,
            expires_at=expires_at,
        )

    def approve_high_value(
        self,
        user: UserDocument,
        confirmation_id: str,
    ) -> OrderConfirmationDocument:
        """Record explicit owner approval for an order confirmation above ₹2,000."""
        conf_hash = _hash_confirmation_id(confirmation_id)
        existing = self._confirmation_repo.get_by_hash(conf_hash)
        if existing is None:
            raise ConfirmationError("Invalid confirmation ID.")
        if existing.user_id != user.id:
            raise ForbiddenAccessError("Confirmation ID belongs to another user.")
        if existing.consumed:
            raise ConfirmationError("Confirmation ID has already been used.")
        if _ensure_utc(existing.expires_at) <= datetime.now(timezone.utc):
            raise ConfirmationError("Confirmation ID has expired.")
        if not existing.requires_high_value_approval:
            raise ConfirmationError("Order does not require high-value approval.")

        cart_version, _, _, _, subtotal, _ = self._validate_cart_for_checkout(user)
        if cart_version != existing.cart_version or subtotal != existing.subtotal:
            raise ConfirmationError(
                "Cart or prices changed since preview; please generate a new order preview."
            )

        approved = self._confirmation_repo.approve_high_value(conf_hash, user.id)
        if approved is None:
            raise ConfirmationError("Unable to approve confirmation ID.")
        return approved

    def place_order(self, user: UserDocument, confirmation_id: str) -> OrderResponse:
        """Atomically consume a valid confirmation ID and place the order."""
        if not confirmation_id or not confirmation_id.strip():
            raise ConfirmationError("Confirmation ID is required.")

        conf_hash = _hash_confirmation_id(confirmation_id)
        now = datetime.now(timezone.utc)
        existing = self._confirmation_repo.get_by_hash(conf_hash)
        if existing is None:
            raise ConfirmationError("Invalid confirmation ID.")
        if existing.user_id != user.id:
            raise ForbiddenAccessError("Confirmation ID does not belong to the authenticated user.")
        if existing.consumed:
            raise ConfirmationError("Confirmation ID has already been used.")
        if _ensure_utc(existing.expires_at) <= now:
            raise ConfirmationError("Confirmation ID has expired.")
        if existing.requires_high_value_approval and not existing.high_value_approved:
            raise ConfirmationError(
                "Orders above ₹2,000 require explicit additional approval before placement."
            )

        cart_version, _, restaurant, verified_items, subtotal, eta = (
            self._validate_cart_for_checkout(user)
        )
        if subtotal > self._settings.high_value_approval_threshold_inr and not existing.high_value_approved:
            raise ConfirmationError(
                "Orders above ₹2,000 require explicit additional approval before placement."
            )
        if cart_version != existing.cart_version:
            raise ConfirmationError(
                "Cart was modified after preview; please generate a new order preview."
            )
        if subtotal != existing.subtotal:
            raise ConfirmationError(
                "Catalog prices changed since preview; please generate a new order preview."
            )

        order_id = f"ord_{uuid.uuid4().hex[:16]}"
        order_doc = OrderDocument(
            id=order_id,
            user_id=user.id,
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            city=restaurant.city,
            items=[OrderItem(**item.model_dump()) for item in verified_items],
            subtotal=subtotal,
            total=subtotal,
            status=OrderStatus.PLACED,
            status_history=[
                OrderStatusEvent(
                    status=OrderStatus.PLACED,
                    timestamp=now,
                    note="Order placed with verified confirmation.",
                )
            ],
            delivery_address=self._delivery_address_for_user(user),
            delivery_lat=eta.delivery_lat,
            delivery_lng=eta.delivery_lng,
            eta_minutes=eta.eta_minutes,
            eta_is_estimate=eta.is_estimate,
            confirmation_hash=conf_hash,
            cart_version=cart_version,
            high_value_approved=existing.high_value_approved,
            created_at=now,
            updated_at=now,
        )

        def _commit(session=None) -> None:
            consumed = self._confirmation_repo.consume_atomically(
                conf_hash,
                user.id,
                cart_version,
                order_id,
                now=now,
                session=session,
            )
            if consumed is None:
                raise ConfirmationError("Confirmation ID could not be consumed atomically.")
            try:
                self._order_repo.create(order_doc, session=session)
            except DuplicateKeyError as exc:
                raise ConfirmationError("Duplicate order confirmation prevented.") from exc
            cleared = self._cart_repo.clear_if_version_matches(
                user.id, cart_version, session=session
            )
            if cleared is None:
                raise ConflictError("Cart version changed during order placement.")

        if _supports_transactions(self._db):
            with self._db.client.start_session() as session:
                session.with_transaction(_commit)
        else:
            _commit(session=None)

        return OrderResponse.from_order_doc(order_doc)

    def _get_owned_order_or_raise(self, user: UserDocument, order_id: str) -> OrderDocument:
        owned = self._order_repo.get_by_id_for_user(order_id, user.id)
        if owned is not None:
            return owned
        any_order = self._order_repo.find_one({"id": order_id})
        if any_order is not None:
            raise ForbiddenAccessError("You do not have permission to access this order.")
        raise NotFoundError(f"Order '{order_id}' not found.")

    def list_orders(
        self,
        user: UserDocument,
        *,
        status: Optional[OrderStatus] = None,
        limit: int = 20,
    ) -> OrderListResponse:
        """List orders belonging exclusively to the authenticated user."""
        orders = self._order_repo.list_for_user(user.id, status=status, limit=limit)
        return OrderListResponse(orders=[OrderResponse.from_order_doc(o) for o in orders])

    def get_order(self, user: UserDocument, order_id: str) -> OrderResponse:
        """Track a specific order owned by the authenticated user."""
        order = self._get_owned_order_or_raise(user, order_id)
        return OrderResponse.from_order_doc(order)

    def cancel_order(
        self,
        user: UserDocument,
        order_id: str,
        *,
        reason: Optional[str] = None,
    ) -> OrderResponse:
        """Cancel a user-owned order if it has not reached OUT_FOR_DELIVERY or terminal state."""
        existing = self._get_owned_order_or_raise(user, order_id)
        if existing.status not in CANCELLABLE_STATUSES:
            raise ConflictError(
                f"Order '{order_id}' cannot be cancelled once in '{existing.status.value}' status."
            )

        now = datetime.now(timezone.utc)
        cancel_reason = (reason.strip() if reason else None) or "Cancelled by customer."
        event = OrderStatusEvent(
            status=OrderStatus.CANCELLED,
            timestamp=now,
            note=cancel_reason,
        )
        updated = self._order_repo.transition_status(
            order_id,
            user.id,
            allowed_from=CANCELLABLE_STATUSES,
            new_status=OrderStatus.CANCELLED,
            event=event,
            extra_fields={
                "cancelled_at": now,
                "cancellation_reason": cancel_reason,
            },
        )
        if updated is None:
            raise ConflictError(
                f"Order '{order_id}' changed state and can no longer be cancelled."
            )
        return OrderResponse.from_order_doc(updated)
