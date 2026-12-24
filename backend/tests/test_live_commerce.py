"""Live MongoDB Atlas end-to-end tests for Checkpoint 04 Commerce Backend."""

import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.database import CollectionName
from app.main import create_app
from app.models import OrderStatus
from app.repositories import OrderRepository
from app.services import OrderSimulatorService


@pytest.mark.live_db
def test_live_atlas_commerce_search_menu_cart_orders_and_simulator(live_db_manager):
    """Verify full commerce workflow against live MongoDB Atlas with clean teardown."""
    settings = get_settings()
    if not settings.has_jwt_secret():
        pytest.skip("JWT_SECRET_KEY is not configured in .env.")

    db = live_db_manager.get_database()
    app = create_app(db=db, settings=settings)

    suffix = uuid.uuid4().hex[:12]
    email_a = f"live_comm_a_{suffix}@example.com"
    email_b = f"live_comm_b_{suffix}@example.com"
    user_ids = []
    order_ids = []

    try:
        with TestClient(app) as client:
            reg_a = client.post(
                "/api/auth/register",
                json={
                    "name": "Live Commerce A",
                    "email": email_a,
                    "password": "AtlasPassword123!",
                    "city": "Bengaluru",
                    "address": "Church Street, Bengaluru",
                    "diet": "veg",
                    "allergens": ["peanut"],
                    "budget": 1000,
                    "latitude": 12.975,
                    "longitude": 77.605,
                },
            )
            assert reg_a.status_code == 201
            user_a_id = reg_a.json()["user"]["id"]
            headers_a = {"Authorization": f"Bearer {reg_a.json()['token']}"}
            user_ids.append(user_a_id)

            eval_b = client.post(
                "/api/eval/token",
                json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500},
            )
            assert eval_b.status_code == 200
            headers_b = {"Authorization": f"Bearer {eval_b.json()['token']}"}
            user_b_id = client.get("/api/me", headers=headers_b).json()["id"]
            user_ids.append(user_b_id)

            # 1. Search & menu on live Atlas
            search_res = client.get(
                "/api/restaurants?city=Bengaluru&is_open=true&max_eta=40",
                headers=headers_a,
            )
            assert search_res.status_code == 200
            assert search_res.json()["total"] > 0

            menu_res = client.get("/api/restaurants/R001/menu", headers=headers_a)
            assert menu_res.status_code == 200
            assert menu_res.json()["total_dishes"] == 25

            # 2. Closed restaurant rejection on live Atlas (R013)
            r013_dish = db[CollectionName.DISHES.value].find_one({"restaurant_id": "R013"})
            assert r013_dish is not None
            assert (
                client.post(
                    "/api/cart/items",
                    headers=headers_a,
                    json={"dish_id": r013_dish["id"], "quantity": 1},
                ).status_code
                == 409
            )

            # 3. Allergen / diet check + duplicate dish ID selection (D0004 = Rava Upma ₹286)
            assert (
                client.post(
                    "/api/cart/items",
                    headers=headers_a,
                    json={"dish_id": "D0010", "quantity": 1},  # peanut
                ).status_code
                == 422
            )
            added = client.post(
                "/api/cart/items",
                headers=headers_a,
                json={"dish_id": "D0004", "quantity": 2},
            )
            assert added.status_code == 200
            assert added.json()["subtotal"] == 572
            assert added.json()["version"] == 2

            # 4. Preview & place order via real Atlas transaction
            preview = client.post("/api/orders/preview", headers=headers_a)
            assert preview.status_code == 200
            conf_id = preview.json()["confirmation_id"]

            placed = client.post(
                "/api/orders", headers=headers_a, json={"confirmation_id": conf_id}
            )
            assert placed.status_code == 201
            order_id = placed.json()["id"]
            order_ids.append(order_id)
            assert placed.json()["status"] == "PLACED"

            # Cross-user order isolation
            assert client.get(f"/api/orders/{order_id}", headers=headers_b).status_code == 403

            # 5. Advance lifecycle on live Atlas and verify cancellation
            sim = OrderSimulatorService(order_repo=OrderRepository(db), settings=settings)
            assert sim.advance_order(order_id).status == OrderStatus.ACCEPTED
            cancelled = client.post(
                f"/api/orders/{order_id}/cancel",
                headers=headers_a,
                json={"reason": "Live test cancel"},
            )
            assert cancelled.status_code == 200
            assert cancelled.json()["status"] == "CANCELLED"
    finally:
        if order_ids:
            db[CollectionName.ORDERS.value].delete_many({"id": {"$in": order_ids}})
        if user_ids:
            db[CollectionName.ORDER_CONFIRMATIONS.value].delete_many(
                {"user_id": {"$in": user_ids}}
            )
            db[CollectionName.CARTS.value].delete_many({"user_id": {"$in": user_ids}})
            db[CollectionName.USERS.value].delete_many({"id": {"$in": user_ids}})
