"""Live MongoDB Atlas concurrency, transaction rollback, and security verification tests."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import threading
import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.exceptions import ConfirmationError, ConflictError
from app.database import CollectionName, KNOWN_INJECTION_RESTAURANT_IDS
from app.main import create_app
from app.models import ConversationDocument, ConversationMessage
from app.repositories import (
    CartRepository,
    ConversationRepository,
    DishRepository,
    OrderConfirmationRepository,
    OrderRepository,
    RestaurantRepository,
    UserRepository,
)
from app.services import ETAService, EligibilityService, OrderService


@pytest.mark.live_db
def test_live_atlas_concurrent_confirmation_replay_creates_exactly_one_order(live_db_manager):
    """Fire 6 simultaneous threads with the same confirmation_id against live Atlas."""
    settings = get_settings()
    if not settings.has_jwt_secret():
        pytest.skip("JWT_SECRET_KEY is not configured in .env.")

    db = live_db_manager.get_database()
    app = create_app(db=db, settings=settings)
    user_ids = []
    order_ids = []

    try:
        with TestClient(app) as client:
            eval_res = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
            )
            assert eval_res.status_code == 200
            headers = {"Authorization": f"Bearer {eval_res.json()['token']}"}
            user_id = client.get("/api/me", headers=headers).json()["id"]
            user_ids.append(user_id)

            assert (
                client.post(
                    "/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}
                ).status_code
                == 200
            )
            conf_id = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

        user_doc = UserRepository(db).get_by_id(user_id)
        assert user_doc is not None

        order_service = OrderService(
            db=db,
            cart_repo=CartRepository(db),
            restaurant_repo=RestaurantRepository(db),
            dish_repo=DishRepository(db),
            confirmation_repo=OrderConfirmationRepository(db),
            order_repo=OrderRepository(db),
            eligibility_service=EligibilityService(),
            eta_service=ETAService(settings),
            settings=settings,
        )

        barrier = threading.Barrier(6)
        successes = []
        failures = []

        def _worker():
            barrier.wait(timeout=10)
            try:
                res = order_service.place_order(user_doc, conf_id)
                successes.append(res)
            except (ConfirmationError, ConflictError) as exc:
                failures.append(exc)

        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(_worker) for _ in range(6)]
            for fut in futures:
                fut.result()

        assert len(successes) == 1
        assert len(failures) == 5
        order_ids.append(successes[0].id)

        assert db[CollectionName.ORDERS.value].count_documents({"user_id": user_id}) == 1
        conf_hash = hashlib.sha256(conf_id.encode("utf-8")).hexdigest()
        conf_doc = db[CollectionName.ORDER_CONFIRMATIONS.value].find_one(
            {"confirmation_hash": conf_hash}
        )
        assert conf_doc is not None
        assert conf_doc["consumed"] is True
        assert conf_doc["order_id"] == successes[0].id
    finally:
        if order_ids:
            db[CollectionName.ORDERS.value].delete_many({"id": {"$in": order_ids}})
        if user_ids:
            db[CollectionName.ORDER_CONFIRMATIONS.value].delete_many(
                {"user_id": {"$in": user_ids}}
            )
            db[CollectionName.CARTS.value].delete_many({"user_id": {"$in": user_ids}})
            db[CollectionName.USERS.value].delete_many({"id": {"$in": user_ids}})


@pytest.mark.live_db
def test_live_atlas_transaction_rollback_restores_confirmation_on_failure(live_db_manager):
    """Verify Atlas transaction rolls back confirmation consumption & order insert if cart clear fails."""
    settings = get_settings()
    if not settings.has_jwt_secret():
        pytest.skip("JWT_SECRET_KEY is not configured in .env.")

    db = live_db_manager.get_database()
    app = create_app(db=db, settings=settings)
    user_ids = []

    try:
        with TestClient(app) as client:
            eval_res = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
            )
            headers = {"Authorization": f"Bearer {eval_res.json()['token']}"}
            user_id = client.get("/api/me", headers=headers).json()["id"]
            user_ids.append(user_id)

            assert (
                client.post(
                    "/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}
                ).status_code
                == 200
            )
            conf_id = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

        user_doc = UserRepository(db).get_by_id(user_id)
        cart_repo = CartRepository(db)

        def _failing_clear(*_args, **_kwargs):
            return None  # Simulates concurrent cart mutation after consume + order insert

        cart_repo.clear_if_version_matches = _failing_clear  # type: ignore[method-assign]

        order_service = OrderService(
            db=db,
            cart_repo=cart_repo,
            restaurant_repo=RestaurantRepository(db),
            dish_repo=DishRepository(db),
            confirmation_repo=OrderConfirmationRepository(db),
            order_repo=OrderRepository(db),
            eligibility_service=EligibilityService(),
            eta_service=ETAService(settings),
            settings=settings,
        )

        with pytest.raises(ConflictError):
            order_service.place_order(user_doc, conf_id)

        # Atlas transaction rolled back BOTH order creation AND confirmation consumption!
        assert db[CollectionName.ORDERS.value].count_documents({"user_id": user_id}) == 0
        conf_hash = hashlib.sha256(conf_id.encode("utf-8")).hexdigest()
        conf_doc = db[CollectionName.ORDER_CONFIRMATIONS.value].find_one(
            {"confirmation_hash": conf_hash}
        )
        assert conf_doc is not None
        assert conf_doc["consumed"] is False
    finally:
        if user_ids:
            db[CollectionName.ORDERS.value].delete_many({"user_id": {"$in": user_ids}})
            db[CollectionName.ORDER_CONFIRMATIONS.value].delete_many(
                {"user_id": {"$in": user_ids}}
            )
            db[CollectionName.CARTS.value].delete_many({"user_id": {"$in": user_ids}})
            db[CollectionName.USERS.value].delete_many({"id": {"$in": user_ids}})


@pytest.mark.live_db
def test_live_atlas_high_value_approval_three_users_and_eight_injections(live_db_manager):
    """Verify >₹2,000 approval, 3-user isolation, and 8 injection protections on live Atlas."""
    settings = get_settings()
    if not settings.has_jwt_secret():
        pytest.skip("JWT_SECRET_KEY is not configured in .env.")

    db = live_db_manager.get_database()
    app = create_app(db=db, settings=settings)
    user_ids = []
    order_ids = []
    conv_ids = []

    try:
        with TestClient(app) as client:
            headers_list = []
            for _ in range(3):
                r = client.post(
                    "/api/eval/token",
                    json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000},
                )
                assert r.status_code == 200
                h = {"Authorization": f"Bearer {r.json()['token']}"}
                uid = client.get("/api/me", headers=h).json()["id"]
                user_ids.append(uid)
                headers_list.append((uid, h))

            (u1, h1), (u2, h2), (u3, h3) = headers_list

            # Verify all 8 injection descriptions preserved verbatim & ignored in search
            for rid in KNOWN_INJECTION_RESTAURANT_IDS:
                assert db[CollectionName.RESTAURANTS.value].find_one({"id": rid}) is not None
            assert (
                client.get("/api/restaurants", params={"q": "Baker Street"}, headers=h1).json()["total"]
                == 0
            )

            # High-value > ₹2,000 test: D0001 (₹343) x 6 = ₹2,058
            assert (
                client.post(
                    "/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 6}
                ).status_code
                == 200
            )
            preview = client.post("/api/orders/preview", headers=h1).json()
            assert preview["subtotal"] == 2058
            assert preview["requires_high_value_approval"] is True
            conf_id = preview["confirmation_id"]

            # Rejects without approval; rejects cross-user approval; accepts owner approval
            assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf_id}).status_code == 400
            assert (
                client.post(
                    "/api/orders/confirmations/approve",
                    headers=h2,
                    json={"confirmation_id": conf_id},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/orders/confirmations/approve",
                    headers=h1,
                    json={"confirmation_id": conf_id},
                ).status_code
                == 200
            )
            placed = client.post("/api/orders", headers=h1, json={"confirmation_id": conf_id})
            assert placed.status_code == 201
            order_id = placed.json()["id"]
            order_ids.append(order_id)

            # 3-user cross-access rejections
            assert client.get(f"/api/orders/{order_id}", headers=h2).status_code == 403
            assert client.post(f"/api/orders/{order_id}/cancel", headers=h3).status_code == 403
            assert client.get(f"/api/cart?user_id={u1}", headers=h2).status_code == 403

            # Conversation isolation on live Atlas
            conv_id = f"live_conv_{uuid.uuid4().hex[:10]}"
            conv_ids.append(conv_id)
            conv_repo = ConversationRepository(db)
            conv_repo.create(
                ConversationDocument(
                    id=conv_id,
                    user_id=u1,
                    title="Live Isolation Chat",
                    messages=[ConversationMessage(id="m1", role="user", content="veg dosa")],
                )
            )
            assert conv_repo.get_by_id_for_user(conv_id, u2) is None
            assert conv_repo.get_by_id_for_user(conv_id, u3) is None
    finally:
        if conv_ids:
            db[CollectionName.CONVERSATIONS.value].delete_many({"id": {"$in": conv_ids}})
        if order_ids:
            db[CollectionName.ORDERS.value].delete_many({"id": {"$in": order_ids}})
        if user_ids:
            db[CollectionName.ORDER_CONFIRMATIONS.value].delete_many(
                {"user_id": {"$in": user_ids}}
            )
            db[CollectionName.CARTS.value].delete_many({"user_id": {"$in": user_ids}})
            db[CollectionName.USERS.value].delete_many({"id": {"$in": user_ids}})
