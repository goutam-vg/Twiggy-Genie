"""Repository contract and isolation tests across all eight MongoDB collections."""

from datetime import datetime, timedelta, timezone

import pytest
from pymongo.errors import DuplicateKeyError

from app.models import (
    CartDocument,
    CartItem,
    ConversationDocument,
    ConversationMessage,
    DietType,
    OrderConfirmationDocument,
    OrderDocument,
    OrderItem,
    OrderStatus,
    OrderStatusEvent,
    TokenRevocationDocument,
    UserDocument,
    UserProfile,
    VegType,
)
from app.repositories import (
    CartRepository,
    ConversationRepository,
    DishRepository,
    IntentRepository,
    OrderConfirmationRepository,
    OrderRepository,
    RestaurantRepository,
    TokenRevocationRepository,
    UserRepository,
)


def test_user_repository_unique_email_and_profile_update(mock_db):
    repo = UserRepository(mock_db)
    user = UserDocument(
        id="usr_1",
        email="Test@Twiggy.in",
        password_hash="hash_1",
        profile=UserProfile(city="Bengaluru", diet=DietType.VEG, allergens=["peanut"]),
    )
    repo.create(user)

    assert repo.get_by_email("test@twiggy.in") is not None
    with pytest.raises(DuplicateKeyError):
        repo.create(
            UserDocument(
                id="usr_2",
                email="test@twiggy.in",
                password_hash="hash_2",
                profile=UserProfile(city="Mumbai", diet=DietType.JAIN),
            )
        )

    updated = repo.update_profile(
        "usr_1",
        UserProfile(city="Pune", diet=DietType.JAIN, allergens=["dairy"], default_budget=600),
    )
    assert updated is not None
    assert updated.profile.city == "Pune"
    assert updated.profile.diet == DietType.JAIN


def test_restaurant_and_dish_repositories_on_seeded_data(seeded_mock_db, dataset_dir):
    rest_repo = RestaurantRepository(seeded_mock_db)
    dish_repo = DishRepository(seeded_mock_db)
    intent_repo = IntentRepository(dataset_dir)

    assert len(intent_repo.list_all()) == 40
    assert intent_repo.get_by_id(6) is not None

    # Injection description words ("Baker Street") must NOT match search query.
    baker_matches = rest_repo.search(city="Pune", query="Baker Street")
    assert baker_matches == []

    # Open filter excludes closed Bengaluru restaurants R013 and R091.
    bengaluru_open = rest_repo.search(city="Bengaluru", is_open=True)
    assert len(bengaluru_open) == 18
    assert all(r.is_open for r in bengaluru_open)

    # Dish lookup by unique ID differentiates duplicate dish names in R001.
    d0003 = dish_repo.get_by_id("D0003")
    d0004 = dish_repo.get_by_id("D0004")
    assert d0003 is not None and d0004 is not None
    assert d0003.name == d0004.name == "Rava Upma"
    assert d0003.price != d0004.price

    # Allergen exclusion + Jain filter + spice_level=0 preservation.
    r001_safe_jain = dish_repo.list_by_restaurant(
        "R001",
        allowed_veg_types=[VegType.VEG],
        jain_only=True,
        excluded_allergens=["peanut", "gluten"],
        max_spice=0,
    )
    assert [d.id for d in r001_safe_jain] == ["D0013"]


def test_cart_versioning_and_single_cart_per_user(mock_db):
    repo = CartRepository(mock_db)
    cart = CartDocument(
        id="cart_1",
        user_id="usr_1",
        restaurant_id="R001",
        restaurant_name="Chaat Hub 1",
        items=[],
        version=1,
    )
    repo.create(cart)

    with pytest.raises(DuplicateKeyError):
        repo.create(CartDocument(id="cart_2", user_id="usr_1"))

    item = CartItem(
        dish_id="D0001",
        dish_name="Mysore Masala Dosa",
        veg_type=VegType.VEG,
        jain_friendly=False,
        spice_level=4,
        allergens=[],
        unit_price=343,
        quantity=1,
        line_total=343,
        prep_minutes=10,
    )
    cart.items = [item]
    cart.subtotal = 343
    cart.item_count = 1
    cart.estimated_prep_minutes = 10

    updated = repo.update_if_version_matches("usr_1", 1, cart)
    assert updated is not None and updated.version == 2

    # Stale version 1 update must fail.
    assert repo.update_if_version_matches("usr_1", 1, cart) is None

    cleared = repo.clear_if_version_matches("usr_1", 2)
    assert cleared is not None and cleared.version == 3 and cleared.items == []


def test_confirmation_atomic_consumption_and_high_value_approval(mock_db):
    repo = OrderConfirmationRepository(mock_db)
    now = datetime.now(timezone.utc)
    item = CartItem(
        dish_id="D0001",
        dish_name="Mysore Masala Dosa",
        veg_type=VegType.VEG,
        jain_friendly=False,
        spice_level=4,
        allergens=[],
        unit_price=343,
        quantity=7,
        line_total=2401,
        prep_minutes=10,
    )
    conf_hash = "b" * 64
    repo.create(
        OrderConfirmationDocument(
            id="conf_hv",
            confirmation_hash=conf_hash,
            user_id="usr_1",
            cart_id="cart_1",
            cart_version=4,
            restaurant_id="R001",
            cart_snapshot=[item],
            subtotal=2401,
            requires_high_value_approval=True,
            expires_at=now + timedelta(minutes=10),
        )
    )

    # Cannot consume before explicit >₹2,000 approval.
    assert repo.consume_atomically(conf_hash, "usr_1", 4, "ord_1", now=now) is None
    # Another user cannot approve it.
    assert repo.approve_high_value(conf_hash, "usr_2") is None
    # Genuine owner approval succeeds.
    approved = repo.approve_high_value(conf_hash, "usr_1")
    assert approved is not None and approved.high_value_approved is True

    # Wrong cart version or wrong user cannot consume.
    assert repo.consume_atomically(conf_hash, "usr_2", 4, "ord_1", now=now) is None
    assert repo.consume_atomically(conf_hash, "usr_1", 3, "ord_1", now=now) is None

    # First valid consume succeeds; second replay attempt fails.
    consumed = repo.consume_atomically(conf_hash, "usr_1", 4, "ord_1", now=now)
    assert consumed is not None and consumed.consumed is True
    assert repo.consume_atomically(conf_hash, "usr_1", 4, "ord_2", now=now) is None


def test_order_conversation_and_token_revocation_repositories(mock_db):
    order_repo = OrderRepository(mock_db)
    conv_repo = ConversationRepository(mock_db)
    rev_repo = TokenRevocationRepository(mock_db)
    now = datetime.now(timezone.utc)

    order = OrderDocument(
        id="ord_10",
        user_id="usr_1",
        restaurant_id="R001",
        restaurant_name="Chaat Hub 1",
        city="Bengaluru",
        items=[
            OrderItem(
                dish_id="D0001",
                dish_name="Mysore Masala Dosa",
                veg_type=VegType.VEG,
                jain_friendly=False,
                spice_level=4,
                allergens=[],
                unit_price=343,
                quantity=1,
                line_total=343,
                prep_minutes=10,
            )
        ],
        subtotal=343,
        total=343,
        status=OrderStatus.PLACED,
        status_history=[OrderStatusEvent(status=OrderStatus.PLACED, note="Order placed")],
        delivery_address="Bengaluru City Centre",
        delivery_lat=12.9716,
        delivery_lng=77.5946,
        eta_minutes=20,
        eta_is_estimate=True,
        confirmation_hash="c" * 64,
        cart_version=1,
    )
    order_repo.create(order)
    assert order_repo.get_by_id_for_user("ord_10", "usr_2") is None

    accepted = order_repo.transition_status(
        "ord_10",
        "usr_1",
        allowed_from=[OrderStatus.PLACED],
        new_status=OrderStatus.ACCEPTED,
        event=OrderStatusEvent(status=OrderStatus.ACCEPTED, note="Accepted"),
    )
    assert accepted is not None and accepted.status == OrderStatus.ACCEPTED

    conv = ConversationDocument(id="conv_1", user_id="usr_1", title="Lunch")
    conv_repo.create(conv)
    assert conv_repo.get_by_id_for_user("conv_1", "usr_2") is None
    updated_conv = conv_repo.append_messages(
        "conv_1",
        "usr_1",
        [ConversationMessage(id="msg_1", role="user", content="veg lunch")],
    )
    assert updated_conv is not None and len(updated_conv.messages) == 1

    rev = TokenRevocationDocument(
        jti="jti_abc",
        user_id="usr_1",
        expires_at=now + timedelta(hours=1),
    )
    rev_repo.revoke(rev)
    rev_repo.revoke(rev)  # idempotent
    assert rev_repo.is_revoked("jti_abc") is True
    assert rev_repo.is_revoked("jti_missing") is False
