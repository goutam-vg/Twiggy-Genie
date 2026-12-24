"""Live MongoDB Atlas verification tests (runs when MONGODB_URI is configured)."""

from datetime import datetime, timedelta, timezone
import uuid

import pytest
from pymongo.errors import DuplicateKeyError

from app.database import (
    CollectionName,
    KNOWN_INJECTION_RESTAURANT_IDS,
    seed_database,
    verify_seeded_database,
)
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


@pytest.mark.live_db
def test_live_mongodb_atlas_seeding_and_verification(live_db_manager, dataset_dir):
    """Verify live Atlas connectivity, indexes, idempotent seeding, and dataset parity."""
    db = live_db_manager.get_database()
    assert live_db_manager.ping()["ok"] is True
    assert live_db_manager.supports_transactions() is True

    first = seed_database(db, dataset_dir, include_text_indexes=True)
    second = seed_database(db, dataset_dir, include_text_indexes=True)

    assert first["restaurants_total"] == 120
    assert first["dishes_total"] == 3000
    assert second["restaurants_upserted"] == 0
    assert second["restaurants_modified"] == 0
    assert second["dishes_upserted"] == 0
    assert second["dishes_modified"] == 0
    assert second["restaurants_total"] == 120
    assert second["dishes_total"] == 3000

    verification = verify_seeded_database(db, dataset_dir, require_text_indexes=True)
    assert verification["checks"]["all_passed"] is True
    assert set(verification["injection_records_verified"]) == set(KNOWN_INJECTION_RESTAURANT_IDS)


@pytest.mark.live_db
def test_live_atlas_catalog_text_indexes_and_repositories(live_db_manager, dataset_dir):
    """Verify restaurant, dish, intent, and text-index queries on live MongoDB Atlas."""
    db = live_db_manager.get_database()
    rest_repo = RestaurantRepository(db)
    dish_repo = DishRepository(db)
    intent_repo = IntentRepository(dataset_dir)

    assert len(intent_repo.list_all()) == 40
    assert "Spice House 7" in intent_repo.get_by_id(6).text

    # Injection text in restaurant descriptions must not match repo search or $text index.
    assert rest_repo.search(city="Pune", query="Baker Street") == []
    text_injection_hits = list(
        db[CollectionName.RESTAURANTS.value].find({"$text": {"$search": '"Baker Street"'}})
    )
    assert text_injection_hits == []

    dosa_text_hits = list(
        db[CollectionName.RESTAURANTS.value].find({"$text": {"$search": "Dosa"}})
    )
    assert len(dosa_text_hits) > 0

    bengaluru_open = rest_repo.search(city="Bengaluru", is_open=True)
    assert len(bengaluru_open) == 18

    d0003 = dish_repo.get_by_id("D0003")
    d0004 = dish_repo.get_by_id("D0004")
    assert d0003 is not None and d0004 is not None
    assert d0003.name == d0004.name == "Rava Upma"
    assert d0003.price != d0004.price

    r001_safe_jain = dish_repo.list_by_restaurant(
        "R001",
        allowed_veg_types=[VegType.VEG],
        jain_only=True,
        excluded_allergens=["peanut", "gluten"],
        max_spice=0,
    )
    assert [d.id for d in r001_safe_jain] == ["D0013"]

    biryani_hits = list(
        db[CollectionName.DISHES.value].find({"$text": {"$search": "Biryani"}})
    )
    assert len(biryani_hits) > 0


@pytest.mark.live_db
def test_live_atlas_user_cart_order_confirmation_and_revocation_repositories(live_db_manager):
    """Verify CRUD, unique constraints, atomic confirmation, transactions, and cleanup on Atlas."""
    db = live_db_manager.get_database()
    suffix = uuid.uuid4().hex[:12]
    user_id = f"live_usr_{suffix}"
    other_user_id = f"live_other_{suffix}"
    email = f"live_{suffix}@test.twiggy.local"
    cart_id = f"live_cart_{suffix}"
    conf_id = f"live_conf_{suffix}"
    order_id = f"live_ord_{suffix}"
    conv_id = f"live_conv_{suffix}"
    jti = f"live_jti_{suffix}"
    conf_hash = (suffix * 6)[:64]

    user_repo = UserRepository(db)
    cart_repo = CartRepository(db)
    conf_repo = OrderConfirmationRepository(db)
    order_repo = OrderRepository(db)
    conv_repo = ConversationRepository(db)
    rev_repo = TokenRevocationRepository(db)

    try:
        user = UserDocument(
            id=user_id,
            email=email,
            password_hash="hashed_pw",
            profile=UserProfile(city="Bengaluru", diet=DietType.VEG, allergens=["peanut"]),
        )
        user_repo.create(user)
        assert user_repo.get_by_id(user_id) is not None

        with pytest.raises(DuplicateKeyError):
            user_repo.create(
                UserDocument(
                    id=other_user_id,
                    email=email.upper(),
                    password_hash="hashed_pw_2",
                    profile=UserProfile(city="Mumbai", diet=DietType.JAIN),
                )
            )

        updated_user = user_repo.update_profile(
            user_id,
            UserProfile(city="Pune", diet=DietType.JAIN, allergens=["dairy"], default_budget=500),
        )
        assert updated_user is not None and updated_user.profile.city == "Pune"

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
        cart = CartDocument(
            id=cart_id,
            user_id=user_id,
            restaurant_id="R001",
            restaurant_name="Chaat Hub 1",
            items=[item],
            version=1,
            subtotal=2401,
            item_count=7,
            estimated_prep_minutes=10,
        )
        cart_repo.create(cart)
        updated_cart = cart_repo.update_if_version_matches(user_id, 1, cart)
        assert updated_cart is not None and updated_cart.version == 2
        assert cart_repo.update_if_version_matches(user_id, 1, cart) is None

        now = datetime.now(timezone.utc)
        conf = OrderConfirmationDocument(
            id=conf_id,
            confirmation_hash=conf_hash,
            user_id=user_id,
            cart_id=cart_id,
            cart_version=2,
            restaurant_id="R001",
            cart_snapshot=[item],
            subtotal=2401,
            requires_high_value_approval=True,
            expires_at=now + timedelta(minutes=10),
        )
        conf_repo.create(conf)
        assert conf_repo.consume_atomically(conf_hash, user_id, 2, order_id, now=now) is None
        assert conf_repo.approve_high_value(conf_hash, other_user_id) is None
        assert conf_repo.approve_high_value(conf_hash, user_id) is not None

        # Execute confirmation consumption + order creation + cart clear inside an Atlas transaction.
        with live_db_manager.session() as session:
            def _tx(sess):
                consumed = conf_repo.consume_atomically(
                    conf_hash, user_id, 2, order_id, now=now, session=sess
                )
                assert consumed is not None and consumed.consumed is True
                order_repo.create(
                    OrderDocument(
                        id=order_id,
                        user_id=user_id,
                        restaurant_id="R001",
                        restaurant_name="Chaat Hub 1",
                        city="Bengaluru",
                        items=[OrderItem(**item.model_dump())],
                        subtotal=2401,
                        total=2401,
                        status=OrderStatus.PLACED,
                        status_history=[
                            OrderStatusEvent(status=OrderStatus.PLACED, note="Placed in live test")
                        ],
                        delivery_address="Pune City Centre",
                        delivery_lat=18.5204,
                        delivery_lng=73.8567,
                        eta_minutes=20,
                        eta_is_estimate=True,
                        confirmation_hash=conf_hash,
                        cart_version=2,
                        high_value_approved=True,
                    ),
                    session=sess,
                )
                cleared = cart_repo.clear_if_version_matches(user_id, 2, session=sess)
                assert cleared is not None and cleared.version == 3

            session.with_transaction(_tx)

        assert order_repo.get_by_id_for_user(order_id, other_user_id) is None
        accepted = order_repo.transition_status(
            order_id,
            user_id,
            allowed_from=[OrderStatus.PLACED],
            new_status=OrderStatus.ACCEPTED,
            event=OrderStatusEvent(status=OrderStatus.ACCEPTED, note="Accepted in live test"),
        )
        assert accepted is not None and accepted.status == OrderStatus.ACCEPTED

        conv_repo.create(ConversationDocument(id=conv_id, user_id=user_id, title="Live Test"))
        assert conv_repo.get_by_id_for_user(conv_id, other_user_id) is None
        appended = conv_repo.append_messages(
            conv_id,
            user_id,
            [ConversationMessage(id=f"msg_{suffix}", role="user", content="hello")],
        )
        assert appended is not None and len(appended.messages) == 1

        rev_repo.revoke(
            TokenRevocationDocument(
                jti=jti,
                user_id=user_id,
                expires_at=now + timedelta(hours=1),
            )
        )
        assert rev_repo.is_revoked(jti) is True
    finally:
        db[CollectionName.USERS.value].delete_many({"id": {"$in": [user_id, other_user_id]}})
        db[CollectionName.CARTS.value].delete_many({"id": cart_id})
        db[CollectionName.ORDER_CONFIRMATIONS.value].delete_many({"id": conf_id})
        db[CollectionName.ORDERS.value].delete_many({"id": order_id})
        db[CollectionName.CONVERSATIONS.value].delete_many({"id": conv_id})
        db[CollectionName.TOKEN_REVOCATIONS.value].delete_many({"jti": jti})
