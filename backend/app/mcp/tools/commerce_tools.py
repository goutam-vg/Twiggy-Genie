"""All eight Twiggy MCP tools delegating directly to existing commerce services."""

from collections.abc import Callable
import logging
from typing import Annotated, Optional

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field
from pymongo.database import Database

from ...core.config import Settings
from ...core.exceptions import (
    AuthError,
    ConfirmationError,
    ConflictError,
    EligibilityError,
    ForbiddenAccessError,
    NotFoundError,
)
from ...models import OrderStatus
from ...repositories import (
    CartRepository,
    DishRepository,
    OrderConfirmationRepository,
    OrderRepository,
    RestaurantRepository,
)
from ...schemas.commerce import AddCartItemRequest, CartResponse, OrderResponse
from ...services import (
    CartService,
    ETAService,
    EligibilityService,
    MenuService,
    OrderService,
    RestaurantSearchService,
)
from ..auth import resolve_authenticated_user
from ..schemas import (
    CartToolOutput,
    GetMenuOutput,
    MCPMenuDishItem,
    OrderToolOutput,
    PreviewOrderOutput,
    SearchRestaurantsOutput,
)

logger = logging.getLogger(__name__)

ACTIVE_ORDER_STATUSES = {
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.OUT_FOR_DELIVERY,
}

_DOMAIN_ERRORS = (
    AuthError,
    ConfirmationError,
    ConflictError,
    EligibilityError,
    ForbiddenAccessError,
    NotFoundError,
    ValueError,
)


def _cart_to_output(cart: CartResponse) -> CartToolOutput:
    return CartToolOutput(
        id=cart.id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant_name,
        items=cart.items,
        version=cart.version,
        subtotal=cart.subtotal,
        item_count=cart.item_count,
        estimated_prep_minutes=cart.estimated_prep_minutes,
        eta=cart.eta,
        is_valid=cart.is_valid,
        validation_errors=cart.validation_errors,
        updated_at=cart.updated_at,
    )


def _order_to_output(order: OrderResponse, *, selection_note: Optional[str] = None) -> OrderToolOutput:
    return OrderToolOutput(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        city=order.city,
        items=order.items,
        subtotal=order.subtotal,
        total=order.total,
        status=order.status,
        status_history=order.status_history,
        delivery_address=order.delivery_address,
        delivery_lat=order.delivery_lat,
        delivery_lng=order.delivery_lng,
        eta_minutes=order.eta_minutes,
        eta_is_estimate=order.eta_is_estimate,
        cart_version=order.cart_version,
        high_value_approved=order.high_value_approved,
        cancelled_at=order.cancelled_at,
        cancellation_reason=order.cancellation_reason,
        created_at=order.created_at,
        updated_at=order.updated_at,
        selection_note=selection_note,
    )


def _build_services(db: Database, settings: Settings):
    rest_repo = RestaurantRepository(db)
    dish_repo = DishRepository(db)
    cart_repo = CartRepository(db)
    conf_repo = OrderConfirmationRepository(db)
    order_repo = OrderRepository(db)
    eta_service = ETAService(settings)
    eligibility_service = EligibilityService()

    return {
        "search": RestaurantSearchService(
            restaurant_repo=rest_repo,
            dish_repo=dish_repo,
            eta_service=eta_service,
            eligibility_service=eligibility_service,
        ),
        "menu": MenuService(
            restaurant_repo=rest_repo,
            dish_repo=dish_repo,
            eta_service=eta_service,
            eligibility_service=eligibility_service,
        ),
        "cart": CartService(
            cart_repo=cart_repo,
            restaurant_repo=rest_repo,
            dish_repo=dish_repo,
            eligibility_service=eligibility_service,
            eta_service=eta_service,
        ),
        "order": OrderService(
            db=db,
            cart_repo=cart_repo,
            restaurant_repo=rest_repo,
            dish_repo=dish_repo,
            confirmation_repo=conf_repo,
            order_repo=order_repo,
            eligibility_service=eligibility_service,
            eta_service=eta_service,
            settings=settings,
        ),
    }


async def _run_domain(fn, *args, **kwargs):
    try:
        return await anyio.to_thread.run_sync(lambda: fn(*args, **kwargs))
    except _DOMAIN_ERRORS as exc:
        raise ToolError(str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during MCP tool execution")
        raise ToolError("Unable to complete tool execution due to an internal error.") from exc


def register_commerce_tools(
    mcp: FastMCP,
    *,
    db_getter: Callable[[], Database],
    settings: Settings,
) -> None:
    """Register all eight official Twiggy Genie MCP tools on `mcp`."""

    @mcp.tool(
        name="search_restaurants",
        description=(
            "Search Twiggy restaurants matching the authenticated user's dietary and allergen restrictions. "
            "Defaults to the user's city and open restaurants, returning canonical restaurant IDs and ETA estimates."
        ),
        annotations=ToolAnnotations(
            title="Search Restaurants",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    async def search_restaurants(
        query: Annotated[
            Optional[str],
            Field(default=None, description="Search term for restaurant name, cuisine, or dish name."),
        ] = None,
        city: Annotated[
            Optional[str],
            Field(default=None, description="City name; defaults to authenticated user's profile city."),
        ] = None,
        cuisine: Annotated[
            Optional[str],
            Field(default=None, description="Optional cuisine filter (e.g. South Indian, Biryani)."),
        ] = None,
        max_price: Annotated[
            Optional[int],
            Field(default=None, gt=0, description="Maximum eligible dish price in INR."),
        ] = None,
        min_rating: Annotated[
            Optional[float],
            Field(default=None, ge=0.0, le=5.0, description="Minimum restaurant rating (0.0-5.0)."),
        ] = None,
        max_eta_minutes: Annotated[
            Optional[int],
            Field(default=None, gt=0, description="Maximum estimated delivery ETA in minutes."),
        ] = None,
        spice_level: Annotated[
            Optional[int],
            Field(default=None, ge=0, le=5, description="Exact dish spice level (0-5)."),
        ] = None,
        min_spice: Annotated[
            Optional[int],
            Field(default=None, ge=0, le=5, description="Minimum dish spice level (0-5)."),
        ] = None,
        max_spice: Annotated[
            Optional[int],
            Field(default=None, ge=0, le=5, description="Maximum dish spice level (0-5)."),
        ] = None,
        only_open: Annotated[
            Optional[bool],
            Field(default=True, description="Filter by open status (True=open only, False=closed only, None=all)."),
        ] = True,
        limit: Annotated[
            int,
            Field(default=20, ge=1, le=50, description="Maximum number of restaurants to return (1-50)."),
        ] = 20,
    ) -> SearchRestaurantsOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        target_city = city.strip() if city and city.strip() else user.profile.city
        eff_min_spice = spice_level if spice_level is not None else min_spice
        eff_max_spice = spice_level if spice_level is not None else max_spice

        result = await _run_domain(
            services["search"].search,
            user.profile,
            city=target_city,
            query=query,
            cuisine=cuisine,
            max_price=max_price,
            min_rating=min_rating,
            max_eta=max_eta_minutes,
            is_open=only_open,
            min_spice=eff_min_spice,
            max_spice=eff_max_spice,
            limit=limit,
        )
        return SearchRestaurantsOutput(
            city_searched=target_city,
            applied_diet=(
                user.profile.active_food_mode.value
                if user.profile.active_food_mode is not None
                else user.profile.diet.value
            ),
            applied_allergens=list(user.profile.allergens),
            total=result.total,
            restaurants=result.restaurants,
        )

    @mcp.tool(
        name="get_menu",
        description=(
            "Retrieve a restaurant's menu using its canonical restaurant_id (e.g., R001). "
            "Returns dishes keyed by unique dish_id with price, veg_type, jain_friendly, spice_level, "
            "allergens, prep_minutes, rating, and eligibility for the authenticated user."
        ),
        annotations=ToolAnnotations(
            title="Get Restaurant Menu",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    async def get_menu(
        restaurant_id: Annotated[
            str,
            Field(pattern=r"^R\d{3}$", description="Canonical restaurant ID (e.g., R001)."),
        ],
        eligible_only: Annotated[
            bool,
            Field(default=False, description="When true, return only dishes safe for the user's profile."),
        ] = False,
        max_price: Annotated[
            Optional[int],
            Field(default=None, gt=0, description="Optional maximum dish price in INR."),
        ] = None,
        min_spice: Annotated[
            Optional[int],
            Field(default=None, ge=0, le=5, description="Optional minimum spice level (0-5)."),
        ] = None,
        max_spice: Annotated[
            Optional[int],
            Field(default=None, ge=0, le=5, description="Optional maximum spice level (0-5)."),
        ] = None,
        query: Annotated[
            Optional[str],
            Field(default=None, description="Optional dish name filter."),
        ] = None,
    ) -> GetMenuOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        menu = await _run_domain(
            services["menu"].get_menu,
            restaurant_id,
            user.profile,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            query=query,
            eligible_only=eligible_only,
        )
        return GetMenuOutput(
            restaurant=menu.restaurant,
            eta_assumption=menu.eta_assumption,
            eta_is_estimate=menu.eta_is_estimate,
            travel_minutes=menu.travel_minutes,
            distance_km=menu.distance_km,
            total_dishes=menu.total_dishes,
            eligible_dishes=menu.eligible_dishes,
            dishes=[MCPMenuDishItem.from_menu_item(item) for item in menu.dishes],
        )

    @mcp.tool(
        name="add_to_cart",
        description=(
            "Add an eligible dish to the authenticated user's single-restaurant cart using unique dish_id "
            "(e.g., D0001). Enforces restaurant availability, diet, allergens, quantity limits, and cart policy."
        ),
        annotations=ToolAnnotations(
            title="Add Item to Cart",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    async def add_to_cart(
        dish_id: Annotated[
            str,
            Field(pattern=r"^D\d{4}$", description="Canonical unique dish ID (e.g., D0001)."),
        ],
        quantity: Annotated[
            int,
            Field(default=1, ge=1, le=50, description="Quantity to add (1-50)."),
        ] = 1,
        clear_existing: Annotated[
            bool,
            Field(
                default=False,
                description="Set true to explicitly clear an existing cart from a different restaurant.",
            ),
        ] = False,
    ) -> CartToolOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        req = AddCartItemRequest(
            dish_id=dish_id,
            quantity=quantity,
            clear_existing=clear_existing,
        )
        cart = await _run_domain(services["cart"].add_item, user, req)
        return _cart_to_output(cart)

    @mcp.tool(
        name="view_cart",
        description=(
            "View the authenticated user's active shopping cart, including restaurant, items, quantities, "
            "server-calculated prices, subtotal, cart version, and live validation status."
        ),
        annotations=ToolAnnotations(
            title="View Cart",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    async def view_cart() -> CartToolOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        cart = await _run_domain(services["cart"].get_cart, user)
        return _cart_to_output(cart)

    @mcp.tool(
        name="preview_order",
        description=(
            "Validate the user's cart against current restaurant availability, dietary/allergen rules, and "
            "catalog prices, and generate a single-use hashed confirmation_id. Does not place an order."
        ),
        annotations=ToolAnnotations(
            title="Preview Order",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    async def preview_order() -> PreviewOrderOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        preview = await _run_domain(services["order"].preview_order, user)

        checks = [
            f"diet_verified={user.profile.diet.value}",
            f"allergens_excluded={user.profile.allergens or ['none']}",
            f"restaurant_open_verified={preview.restaurant_id}",
            f"catalog_prices_verified_cart_v={preview.cart_version}",
        ]
        if preview.requires_high_value_approval:
            checks.append(
                "high_value_approval_required: subtotal exceeds ₹2,000; explicit user approval via "
                "POST /api/orders/confirmations/approve is required before place_order."
            )
        if user.profile.default_budget is not None and preview.subtotal > user.profile.default_budget:
            checks.append(
                f"budget_notice: subtotal ₹{preview.subtotal} exceeds default profile budget ₹{user.profile.default_budget:g}."
            )

        return PreviewOrderOutput(
            confirmation_id=preview.confirmation_id,
            expires_at=preview.expires_at,
            restaurant_id=preview.restaurant_id,
            restaurant_name=preview.restaurant_name,
            city=preview.city,
            items=preview.items,
            subtotal=preview.subtotal,
            total=preview.total,
            cart_version=preview.cart_version,
            delivery_address=preview.delivery_address,
            eta=preview.eta,
            requires_high_value_approval=preview.requires_high_value_approval,
            high_value_approved=preview.high_value_approved,
            safety_checks=checks,
        )

    @mcp.tool(
        name="place_order",
        description=(
            "Place an order by atomically consuming a valid, unexpired confirmation_id from preview_order. "
            "Rejects missing/invalid/expired/reused confirmations, modified carts, closed restaurants, and "
            "orders above ₹2,000 lacking explicit user approval."
        ),
        annotations=ToolAnnotations(
            title="Place Order",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    async def place_order(
        confirmation_id: Annotated[
            str,
            Field(min_length=16, description="Single-use confirmation ID from preview_order."),
        ],
    ) -> OrderToolOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        order = await _run_domain(services["order"].place_order, user, confirmation_id)
        return _order_to_output(order)

    @mcp.tool(
        name="track_order",
        description=(
            "Track an order owned by the authenticated user. If order_id is omitted, returns the user's "
            "most recent active order (or latest order if none are active)."
        ),
        annotations=ToolAnnotations(
            title="Track Order",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    async def track_order(
        order_id: Annotated[
            Optional[str],
            Field(default=None, description="Optional order ID; omits to track latest active order."),
        ] = None,
    ) -> OrderToolOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        if order_id is not None and order_id.strip():
            order = await _run_domain(services["order"].get_order, user, order_id.strip())
            return _order_to_output(order)

        order_list = await _run_domain(services["order"].list_orders, user, limit=20)
        if not order_list.orders:
            raise ToolError("No orders found for the authenticated user.")

        active = next(
            (o for o in order_list.orders if o.status in ACTIVE_ORDER_STATUSES),
            None,
        )
        if active is not None:
            return _order_to_output(active, selection_note="Returned most recent active order.")
        return _order_to_output(
            order_list.orders[0],
            selection_note="No active order; returned most recent order.",
        )

    @mcp.tool(
        name="cancel_order",
        description=(
            "Cancel an order owned by the authenticated user when lifecycle permits "
            "(PLACED, ACCEPTED, or PREPARING; rejected once OUT_FOR_DELIVERY or DELIVERED)."
        ),
        annotations=ToolAnnotations(
            title="Cancel Order",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    async def cancel_order(
        order_id: Annotated[
            str,
            Field(min_length=4, description="Canonical order ID to cancel."),
        ],
        reason: Annotated[
            Optional[str],
            Field(default=None, max_length=300, description="Optional cancellation reason."),
        ] = None,
    ) -> OrderToolOutput:
        user = await resolve_authenticated_user(db_getter, settings)
        services = _build_services(db_getter(), settings)
        order = await _run_domain(services["order"].cancel_order, user, order_id, reason=reason)
        return _order_to_output(order)
