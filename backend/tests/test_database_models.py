"""Unit tests for Pydantic models, database schema rules, and URI redaction."""

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.core.config import redact_mongo_uri
from app.database import COLLECTION_INDEX_SPECS, REQUIRED_COLLECTIONS
from app.models import (
    CartDocument,
    CartItem,
    DietType,
    DishDocument,
    OrderConfirmationDocument,
    OrderDocument,
    OrderItem,
    OrderStatus,
    RestaurantDocument,
    UserDocument,
    UserProfile,
    VegType,
)


def test_required_collections_exact_list():
    assert REQUIRED_COLLECTIONS == (
        "users",
        "restaurants",
        "dishes",
        "carts",
        "orders",
        "order_confirmations",
        "conversations",
        "token_revocations",
    )
    assert set(COLLECTION_INDEX_SPECS.keys()) == set(REQUIRED_COLLECTIONS)


def test_redact_mongo_uri_hides_credentials():
    raw = "mongodb+srv://alice:SuperSecret123@cluster0.abcd.mongodb.net/twiggy?retryWrites=true"
    redacted = redact_mongo_uri(raw)
    assert "alice" not in redacted
    assert "SuperSecret123" not in redacted
    assert "cluster0.abcd.mongodb.net" in redacted
    assert redact_mongo_uri(None) == "<unset>"


def test_user_profile_normalizes_allergens_and_accepts_all_diets():
    for diet in ("veg", "jain", "eggetarian", "nonveg"):
        profile = UserProfile(
            city=" Bengaluru ",
            diet=DietType(diet),
            allergens=[" Peanut ", "PEANUT", "Tree_Nut", ""],
            default_budget=500,
        )
        assert profile.city == "Bengaluru"
        assert profile.allergens == ["peanut", "tree_nut"]

    user = UserDocument(
        id="usr_1",
        email="  Alice@Example.COM ",
        password_hash="hashed",
        profile=UserProfile(city="Mumbai", diet=DietType.VEG),
    )
    assert user.email == "alice@example.com"


def test_dish_allows_spice_level_zero_and_rejects_out_of_range():
    dish = DishDocument(
        id="D0013",
        restaurant_id="R001",
        name="Idli Sambar (Regular)",
        veg_type=VegType.VEG,
        jain_friendly=True,
        spice_level=0,
        allergens=[],
        price=286,
        prep_minutes=12,
        rating=4.2,
    )
    assert dish.spice_level == 0

    with pytest.raises(ValidationError):
        DishDocument(
            id="D9999",
            restaurant_id="R001",
            name="Bad Spice",
            veg_type=VegType.VEG,
            jain_friendly=False,
            spice_level=6,
            allergens=[],
            price=100,
            prep_minutes=10,
            rating=4.0,
        )


def test_restaurant_preserves_is_open_and_rejects_invalid_id():
    rest = RestaurantDocument(
        id="R013",
        name="Spice Junction 13",
        city="Bengaluru",
        cuisine="Street Food",
        description="Street Food favourites in Bengaluru, cooked fresh.",
        lat=12.91177,
        lng=77.5361,
        rating=3.6,
        open_hours="10:00-23:00",
        is_open=False,
        price_band=3,
    )
    assert rest.is_open is False

    with pytest.raises(ValidationError):
        RestaurantDocument(
            id="BAD",
            name="Test",
            city="Bengaluru",
            cuisine="South Indian",
            description="Test",
            lat=12.9,
            lng=77.5,
            rating=4.0,
            open_hours="10:00-23:00",
            is_open=True,
            price_band=2,
        )


def test_order_confirmation_and_order_models():
    now = datetime.now(timezone.utc)
    item = CartItem(
        dish_id="D0001",
        dish_name="Mysore Masala Dosa",
        veg_type=VegType.VEG,
        jain_friendly=False,
        spice_level=4,
        allergens=[],
        unit_price=343,
        quantity=2,
        line_total=686,
        prep_minutes=10,
    )
    cart = CartDocument(
        id="cart_1",
        user_id="usr_1",
        restaurant_id="R001",
        restaurant_name="Chaat Hub 1",
        items=[item],
        version=2,
        subtotal=686,
        item_count=2,
        estimated_prep_minutes=10,
    )
    conf = OrderConfirmationDocument(
        id="conf_1",
        confirmation_hash="a" * 64,
        user_id=cart.user_id,
        cart_id=cart.id,
        cart_version=cart.version,
        restaurant_id="R001",
        cart_snapshot=cart.items,
        subtotal=cart.subtotal,
        expires_at=now + timedelta(minutes=10),
    )
    assert conf.consumed is False

    order = OrderDocument(
        id="ord_1",
        user_id="usr_1",
        restaurant_id="R001",
        restaurant_name="Chaat Hub 1",
        city="Bengaluru",
        items=[OrderItem(**item.model_dump())],
        subtotal=686,
        total=686,
        status=OrderStatus.PLACED,
        delivery_address="Bengaluru City Centre",
        delivery_lat=12.9716,
        delivery_lng=77.5946,
        eta_minutes=20,
        eta_is_estimate=True,
        confirmation_hash="a" * 64,
        cart_version=2,
    )
    assert order.status == OrderStatus.PLACED
