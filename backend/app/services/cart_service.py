"""Cart management service enforcing single-restaurant binding, eligibility, and versioning."""

from typing import List, Optional
import uuid

from pymongo.errors import DuplicateKeyError

from ..core.exceptions import ConflictError, EligibilityError, NotFoundError
from ..models import CartDocument, CartItem, DishDocument, RestaurantDocument, UserDocument
from ..repositories import CartRepository, DishRepository, RestaurantRepository
from ..schemas.commerce import AddCartItemRequest, CartResponse, ETAEstimate
from .eligibility_service import EligibilityService
from .eta_service import ETAService


class CartService:
    """Manages per-user shopping carts with server-side totals and optimistic versioning."""

    def __init__(
        self,
        *,
        cart_repo: CartRepository,
        restaurant_repo: RestaurantRepository,
        dish_repo: DishRepository,
        eligibility_service: EligibilityService,
        eta_service: ETAService,
    ) -> None:
        self._cart_repo = cart_repo
        self._restaurant_repo = restaurant_repo
        self._dish_repo = dish_repo
        self._eligibility_service = eligibility_service
        self._eta_service = eta_service

    def _get_or_create_cart(self, user: UserDocument) -> CartDocument:
        existing = self._cart_repo.get_by_user_id(user.id)
        if existing is not None:
            return existing

        cart = CartDocument(id=f"cart_{uuid.uuid4().hex}", user_id=user.id, version=1)
        try:
            return self._cart_repo.create(cart)
        except DuplicateKeyError:
            fetched = self._cart_repo.get_by_user_id(user.id)
            if fetched is None:
                raise
            return fetched

    @staticmethod
    def _recompute_totals(cart: CartDocument) -> CartDocument:
        recomputed_items: List[CartItem] = []
        for item in cart.items:
            recomputed_items.append(
                CartItem(
                    dish_id=item.dish_id,
                    dish_name=item.dish_name,
                    veg_type=item.veg_type,
                    jain_friendly=item.jain_friendly,
                    spice_level=item.spice_level,
                    allergens=item.allergens,
                    unit_price=item.unit_price,
                    quantity=item.quantity,
                    line_total=item.unit_price * item.quantity,
                    prep_minutes=item.prep_minutes,
                )
            )
        cart.items = recomputed_items
        cart.subtotal = sum(i.line_total for i in recomputed_items)
        cart.item_count = sum(i.quantity for i in recomputed_items)
        cart.estimated_prep_minutes = max((i.prep_minutes for i in recomputed_items), default=0)
        if not recomputed_items:
            cart.restaurant_id = None
            cart.restaurant_name = None
        return cart

    def _to_response(self, cart: CartDocument, user: UserDocument) -> CartResponse:
        eta: Optional[ETAEstimate] = None
        validation_errors: List[str] = []
        if cart.restaurant_id and cart.items:
            rest = self._restaurant_repo.get_by_id(cart.restaurant_id)
            if rest is None:
                validation_errors.append(f"Restaurant '{cart.restaurant_id}' no longer exists.")
            else:
                if not rest.is_open:
                    validation_errors.append(
                        f"Restaurant '{rest.name}' ({rest.id}) is currently closed."
                    )
                eta = self._eta_service.estimate_eta(
                    restaurant=rest,
                    user_profile=user.profile,
                    prep_minutes=cart.estimated_prep_minutes,
                )
            dishes_by_id = {
                d.id: d
                for d in self._dish_repo.get_by_ids([item.dish_id for item in cart.items])
            }
            for item in cart.items:
                dish = dishes_by_id.get(item.dish_id)
                if dish is None:
                    validation_errors.append(f"Dish '{item.dish_id}' is no longer available.")
                    continue
                check = self._eligibility_service.check_dish(dish, user.profile)
                if not check.eligible:
                    validation_errors.append(
                        f"Dish '{dish.name}' ({dish.id}): {'; '.join(check.reasons)}"
                    )

        return CartResponse(
            id=cart.id,
            user_id=cart.user_id,
            restaurant_id=cart.restaurant_id,
            restaurant_name=cart.restaurant_name,
            items=cart.items,
            version=cart.version,
            subtotal=cart.subtotal,
            item_count=cart.item_count,
            estimated_prep_minutes=cart.estimated_prep_minutes,
            eta=eta,
            is_valid=len(validation_errors) == 0,
            validation_errors=validation_errors,
            updated_at=cart.updated_at,
        )

    def _validate_dish_for_user(
        self,
        dish_id: str,
        user: UserDocument,
    ) -> tuple[DishDocument, RestaurantDocument]:
        dish = self._dish_repo.get_by_id(dish_id)
        if dish is None:
            raise NotFoundError(f"Dish '{dish_id}' not found.")
        restaurant = self._restaurant_repo.get_by_id(dish.restaurant_id)
        if restaurant is None:
            raise NotFoundError(f"Restaurant '{dish.restaurant_id}' not found.")
        if not restaurant.is_open:
            raise ConflictError(
                f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders."
            )
        check = self._eligibility_service.check_dish(dish, user.profile)
        if not check.eligible:
            raise EligibilityError("; ".join(check.reasons))
        return dish, restaurant

    def get_cart(self, user: UserDocument) -> CartResponse:
        """Return the authenticated user's cart."""
        cart = self._get_or_create_cart(user)
        return self._to_response(cart, user)

    def add_item(self, user: UserDocument, req: AddCartItemRequest) -> CartResponse:
        """Add an eligible dish to the user's cart using unique `dish_id`."""
        dish, restaurant = self._validate_dish_for_user(req.dish_id, user)
        cart = self._get_or_create_cart(user)

        if req.clear_existing:
            cart.items = []
        elif cart.items and cart.restaurant_id != restaurant.id:
            raise ConflictError(
                f"Cart already contains items from {cart.restaurant_name} ({cart.restaurant_id}). "
                f"Clear your cart before adding dishes from {restaurant.name} ({restaurant.id})."
            )

        cart.restaurant_id = restaurant.id
        cart.restaurant_name = restaurant.name

        updated = False
        new_items: List[CartItem] = []
        for item in cart.items:
            if item.dish_id == dish.id:
                new_qty = item.quantity + req.quantity
                if new_qty > 50:
                    raise ValueError("Item quantity in cart cannot exceed 50.")
                new_items.append(
                    CartItem(
                        dish_id=dish.id,
                        dish_name=dish.name,
                        veg_type=dish.veg_type,
                        jain_friendly=dish.jain_friendly,
                        spice_level=dish.spice_level,
                        allergens=dish.allergens,
                        unit_price=dish.price,
                        quantity=new_qty,
                        line_total=dish.price * new_qty,
                        prep_minutes=dish.prep_minutes,
                    )
                )
                updated = True
            else:
                new_items.append(item)

        if not updated:
            new_items.append(
                CartItem(
                    dish_id=dish.id,
                    dish_name=dish.name,
                    veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly,
                    spice_level=dish.spice_level,
                    allergens=dish.allergens,
                    unit_price=dish.price,
                    quantity=req.quantity,
                    line_total=dish.price * req.quantity,
                    prep_minutes=dish.prep_minutes,
                )
            )

        cart.items = new_items
        self._recompute_totals(cart)
        saved = self._cart_repo.update_if_version_matches(user.id, cart.version, cart)
        if saved is None:
            raise ConflictError("Cart was modified concurrently. Please retry.")
        return self._to_response(saved, user)

    def update_item_quantity(
        self,
        user: UserDocument,
        dish_id: str,
        quantity: int,
    ) -> CartResponse:
        """Update the quantity of an item already present in the user's cart."""
        if quantity < 1 or quantity > 50:
            raise ValueError("Quantity must be between 1 and 50.")

        cart = self._get_or_create_cart(user)
        if not any(i.dish_id == dish_id for i in cart.items):
            raise NotFoundError(f"Dish '{dish_id}' is not in the cart.")

        dish, _ = self._validate_dish_for_user(dish_id, user)
        new_items: List[CartItem] = []
        for item in cart.items:
            if item.dish_id == dish_id:
                new_items.append(
                    CartItem(
                        dish_id=dish.id,
                        dish_name=dish.name,
                        veg_type=dish.veg_type,
                        jain_friendly=dish.jain_friendly,
                        spice_level=dish.spice_level,
                        allergens=dish.allergens,
                        unit_price=dish.price,
                        quantity=quantity,
                        line_total=dish.price * quantity,
                        prep_minutes=dish.prep_minutes,
                    )
                )
            else:
                new_items.append(item)

        cart.items = new_items
        self._recompute_totals(cart)
        saved = self._cart_repo.update_if_version_matches(user.id, cart.version, cart)
        if saved is None:
            raise ConflictError("Cart was modified concurrently. Please retry.")
        return self._to_response(saved, user)

    def remove_item(self, user: UserDocument, dish_id: str) -> CartResponse:
        """Remove a specific dish from the user's cart by `dish_id`."""
        cart = self._get_or_create_cart(user)
        remaining = [i for i in cart.items if i.dish_id != dish_id]
        if len(remaining) == len(cart.items):
            raise NotFoundError(f"Dish '{dish_id}' is not in the cart.")

        cart.items = remaining
        self._recompute_totals(cart)
        saved = self._cart_repo.update_if_version_matches(user.id, cart.version, cart)
        if saved is None:
            raise ConflictError("Cart was modified concurrently. Please retry.")
        return self._to_response(saved, user)

    def clear_cart(self, user: UserDocument) -> CartResponse:
        """Explicitly clear all items from the authenticated user's cart."""
        cart = self._get_or_create_cart(user)
        cleared = self._cart_repo.clear_if_version_matches(user.id, cart.version)
        if cleared is None:
            raise ConflictError("Cart was modified concurrently. Please retry.")
        return self._to_response(cleared, user)
