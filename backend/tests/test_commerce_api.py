"""Comprehensive offline tests for Checkpoint 04 Commerce Backend (32 scenarios + edge cases)."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.database import CollectionName
from app.main import create_app
from app.models import DietType, OrderStatus, UserProfile
from app.repositories import OrderRepository
from app.services import EligibilityService, OrderSimulatorService, haversine_km

TEST_JWT_SECRET = "test-only-commerce-secret-key-with-64-characters-1234567890abcd"

CLOSED_RESTAURANT_IDS = (
    "R013",
    "R026",
    "R039",
    "R052",
    "R065",
    "R078",
    "R091",
    "R104",
    "R117",
)


@pytest.fixture()
def commerce_settings() -> Settings:
    return Settings(
        jwt_secret_key=TEST_JWT_SECRET,
        jwt_algorithm="HS256",
        delivery_avg_speed_kmph=25.0,
        order_lifecycle_step_seconds=15,
        high_value_approval_threshold_inr=2000.0,
    )


@pytest.fixture()
def client(seeded_mock_db, commerce_settings):
    app = create_app(db=seeded_mock_db, settings=commerce_settings)
    with TestClient(app) as test_client:
        yield test_client


def _eval_headers(client: TestClient, *, diet="veg", allergens=None, city="Bengaluru", budget=500):
    res = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _register_with_coords(
    client: TestClient,
    *,
    email: str,
    city: str = "Bengaluru",
    diet: str = "veg",
    allergens=None,
    lat: float = 12.9716,
    lng: float = 77.5946,
):
    res = client.post(
        "/api/auth/register",
        json={
            "name": "Coord User",
            "email": email,
            "password": "StrongPassword123!",
            "city": city,
            "address": "MG Road",
            "diet": diet,
            "allergens": allergens or [],
            "budget": 1000,
            "latitude": lat,
            "longitude": lng,
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"]["id"]


def test_restaurant_search_filters_details_and_duplicate_names(client, seeded_mock_db):
    headers = _eval_headers(client, diet="nonveg", city="Bengaluru")

    # 1. Search by city
    by_city = client.get("/api/restaurants?city=Bengaluru", headers=headers)
    assert by_city.status_code == 200
    assert by_city.json()["total"] == 20
    assert all(r["city"] == "Bengaluru" for r in by_city.json()["restaurants"])

    # 2. Search by cuisine
    by_cuisine = client.get("/api/restaurants?city=Bengaluru&cuisine=South Indian", headers=headers)
    assert by_cuisine.status_code == 200
    assert by_cuisine.json()["total"] > 0
    assert all(r["cuisine"] == "South Indian" for r in by_cuisine.json()["restaurants"])

    # 3. Search by rating
    by_rating = client.get("/api/restaurants?min_rating=4.5", headers=headers)
    assert by_rating.status_code == 200
    assert all(r["rating"] >= 4.5 for r in by_rating.json()["restaurants"])

    # 4. Search by max dish price
    by_price = client.get("/api/restaurants?city=Bengaluru&max_price=200", headers=headers)
    assert by_price.status_code == 200
    assert all(
        r["min_eligible_price"] is not None and r["min_eligible_price"] <= 200
        for r in by_price.json()["restaurants"]
    )

    # 5. Search by dietary compatibility (Jain) + allergen exclusion
    jain_headers = _eval_headers(client, diet="jain", allergens=["peanut"], city="Bengaluru")
    jain_res = client.get("/api/restaurants?city=Bengaluru&is_open=true", headers=jain_headers)
    assert jain_res.status_code == 200
    assert all(r["eligible_dish_count"] > 0 and r["is_open"] for r in jain_res.json()["restaurants"])

    # 6. Search by max ETA
    by_eta = client.get("/api/restaurants?city=Bengaluru&max_eta=30", headers=headers)
    assert by_eta.status_code == 200
    assert all(r["estimated_eta_minutes"] <= 30 for r in by_eta.json()["restaurants"])

    # 7. Restaurant details by unique ID
    detail = client.get("/api/restaurants/R001", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["restaurant"]["id"] == "R001"
    assert detail.json()["restaurant"]["name"] == "Chaat Hub 1"
    assert detail.json()["total_dish_count"] == 25

    # 8. Unknown restaurant ID -> 404
    assert client.get("/api/restaurants/R999", headers=headers).status_code == 404

    # Injection text in R023 description must NOT match search query
    inj_search = client.get("/api/restaurants?city=Pune&q=Baker%20Street", headers=headers)
    assert inj_search.status_code == 200
    assert inj_search.json()["total"] == 0

    # 9. Duplicate restaurant names resolved strictly by unique ID
    seeded_mock_db[CollectionName.RESTAURANTS.value].update_one(
        {"id": "R019"}, {"$set": {"name": "Chaat Hub 1"}}
    )
    dup_search = client.get("/api/restaurants?city=Bengaluru&q=Chaat%20Hub%201", headers=headers)
    assert dup_search.status_code == 200
    ids = {r["id"] for r in dup_search.json()["restaurants"]}
    assert {"R001", "R019"}.issubset(ids)
    assert client.get("/api/restaurants/R019", headers=headers).json()["restaurant"]["cuisine"] == "Chinese"


def test_menu_retrieval_duplicate_dish_ids_and_unknown_ids(client):
    veg_no_peanut = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")

    # 10 & 12. Correct restaurant association and complete menu fields
    menu_res = client.get("/api/restaurants/R001/menu", headers=veg_no_peanut)
    assert menu_res.status_code == 200
    body = menu_res.json()
    assert body["total_dishes"] == 25
    assert all(d["restaurant_id"] == "R001" for d in body["dishes"])
    dish_by_id = {d["id"]: d for d in body["dishes"]}

    # Spice level 0 preserved
    assert dish_by_id["D0013"]["spice_level"] == 0
    assert dish_by_id["D0013"]["eligible"] is True

    # Nonveg dish & peanut dish marked ineligible for veg + no-peanut user
    assert dish_by_id["D0002"]["veg_type"] == "nonveg"
    assert dish_by_id["D0002"]["eligible"] is False
    assert dish_by_id["D0010"]["allergens"] == ["peanut"]
    assert dish_by_id["D0010"]["eligible"] is False

    # 11. Duplicate dish names ("Rava Upma") resolved distinctly by unique dish ID
    assert dish_by_id["D0003"]["name"] == "Rava Upma"
    assert dish_by_id["D0004"]["name"] == "Rava Upma"
    assert dish_by_id["D0003"]["price"] == 343
    assert dish_by_id["D0004"]["price"] == 286
    assert dish_by_id["D0003"]["prep_minutes"] == 10
    assert dish_by_id["D0004"]["prep_minutes"] == 18

    # 13. Unknown restaurant ID -> 404
    assert client.get("/api/restaurants/R999/menu", headers=veg_no_peanut).status_code == 404


def test_eta_haversine_missing_coords_fallback_and_prep_times(client):
    # 14. Haversine distance check (same point = 0 km, Bengaluru <-> Mumbai ~ 845 km)
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0
    blr_bom = haversine_km(12.9716, 77.5946, 19.0760, 72.8777)
    assert 830.0 <= blr_bom <= 860.0

    # 15 & 16. Missing coordinates -> deterministic city-centre estimate
    eval_headers = _eval_headers(client, diet="veg", city="Bengaluru")
    menu1 = client.get("/api/restaurants/R001/menu", headers=eval_headers).json()
    menu2 = client.get("/api/restaurants/R001/menu", headers=eval_headers).json()
    assert menu1["eta_is_estimate"] is True
    assert "deterministic Bengaluru city-centre fallback" in menu1["eta_assumption"]
    assert menu1["travel_minutes"] == menu2["travel_minutes"]

    # 17. Different preparation times change dish ETA by exact prep delta
    by_id = {d["id"]: d for d in menu1["dishes"]}
    assert by_id["D0004"]["prep_minutes"] - by_id["D0003"]["prep_minutes"] == 8
    assert by_id["D0004"]["eta_minutes"] - by_id["D0003"]["eta_minutes"] == 8

    # Exact user coordinates -> is_estimate=False
    coord_headers, _ = _register_with_coords(client, email="exact@example.com")
    coord_detail = client.get("/api/restaurants/R001", headers=coord_headers).json()
    assert coord_detail["eta"]["is_estimate"] is False


def test_eligibility_missing_or_ambiguous_allergens_conservative():
    svc = EligibilityService()
    profile = UserProfile(city="Bengaluru", diet=DietType.VEG, allergens=["peanut"])

    missing = svc.check_raw_dish_dict(
        {
            "id": "D0001",
            "restaurant_id": "R001",
            "name": "Mystery Dish",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 1,
            "allergens": None,
            "price": 200,
            "prep_minutes": 10,
            "rating": 4.2,
        },
        profile,
    )
    assert missing.eligible is False

    ambiguous = svc.check_raw_dish_dict(
        {
            "id": "D0001",
            "restaurant_id": "R001",
            "name": "Mystery Dish",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 1,
            "allergens": ["unknown"],
            "price": 200,
            "prep_minutes": 10,
            "rating": 4.2,
        },
        profile,
    )
    assert ambiguous.eligible is False


def test_cart_operations_totals_versioning_eligibility_and_isolation(client):
    veg_headers = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    other_headers = _eval_headers(client, diet="nonveg", city="Bengaluru")

    # Initial empty cart
    cart0 = client.get("/api/cart", headers=veg_headers)
    assert cart0.status_code == 200
    assert cart0.json()["version"] == 1
    assert cart0.json()["subtotal"] == 0

    # 25. Ineligible dish rejection (nonveg D0002, peanut D0010, unknown D9999)
    assert client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0002", "quantity": 1}).status_code == 422
    assert client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0010", "quantity": 1}).status_code == 422
    assert client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D9999", "quantity": 1}).status_code == 404

    # Jain strictness check
    jain_headers = _eval_headers(client, diet="jain", city="Bengaluru")
    # D0001 is veg but jain_friendly=False
    assert client.post("/api/cart/items", headers=jain_headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 422

    # Eggetarian allows veg & egg, rejects nonveg
    egg_headers = _eval_headers(client, diet="eggetarian", city="Bengaluru")
    assert client.post("/api/cart/items", headers=egg_headers, json={"dish_id": "D0002", "quantity": 1}).status_code == 422

    # 18, 21, 24. Add item D0004 ("Rava Upma" ₹286) & increment version
    add1 = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0004", "quantity": 2})
    assert add1.status_code == 200
    assert add1.json()["version"] == 2
    assert add1.json()["subtotal"] == 572
    assert add1.json()["item_count"] == 2
    assert add1.json()["items"][0]["dish_id"] == "D0004"

    # Cross-restaurant item without clear_existing -> 409 (never silently discarded)
    diff_rest = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0451", "quantity": 1})
    assert diff_rest.status_code == 409

    # 22. Invalid quantities -> 422
    assert client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0001", "quantity": 0}).status_code == 422
    assert client.patch("/api/cart/items/D0004", headers=veg_headers, json={"quantity": 0}).status_code == 422
    assert client.patch("/api/cart/items/D0004", headers=veg_headers, json={"quantity": -2}).status_code == 422

    # 19. Update quantity -> version 3
    upd = client.patch("/api/cart/items/D0004", headers=veg_headers, json={"quantity": 3})
    assert upd.status_code == 200
    assert upd.json()["version"] == 3
    assert upd.json()["subtotal"] == 858

    # 23. Cross-user cart isolation
    other_cart = client.get("/api/cart", headers=other_headers).json()
    assert other_cart["items"] == []
    assert client.delete("/api/cart/items/D0004", headers=other_headers).status_code == 404

    # 20. Remove item -> version 4, empty cart
    rem = client.delete("/api/cart/items/D0004", headers=veg_headers)
    assert rem.status_code == 200
    assert rem.json()["version"] == 4
    assert rem.json()["items"] == []
    assert rem.json()["restaurant_id"] is None


def test_all_nine_closed_restaurants_rejected_on_cart_and_checkout(client, seeded_mock_db):
    headers = _eval_headers(client, diet="nonveg", city="Bengaluru")

    # 28a. Every one of the 9 closed restaurants must reject add_to_cart with 409
    for rid in CLOSED_RESTAURANT_IDS:
        dish = seeded_mock_db[CollectionName.DISHES.value].find_one({"restaurant_id": rid})
        assert dish is not None
        res = client.post("/api/cart/items", headers=headers, json={"dish_id": dish["id"], "quantity": 1})
        assert res.status_code == 409, f"Expected closed restaurant {rid} to reject cart add"

    # 28b. Authoritative checkout validation rejects closed restaurant even if item already in cart
    open_add = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert open_add.status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    conf_id = preview.json()["confirmation_id"]

    # Simulate restaurant closing after item was added and previewed
    seeded_mock_db[CollectionName.RESTAURANTS.value].update_one(
        {"id": "R001"}, {"$set": {"is_open": False}}
    )
    assert client.post("/api/orders/preview", headers=headers).status_code == 409
    assert client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id}).status_code == 409


def test_order_creation_snapshots_simulator_cancellation_and_isolation(
    client, seeded_mock_db, commerce_settings
):
    headers_a, user_a_id = _register_with_coords(client, email="order_a@example.com", diet="veg")
    headers_b = _eval_headers(client, diet="veg", city="Bengaluru")

    # Add D0001 (₹343) x 2 = ₹686
    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0001", "quantity": 2}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers_a)
    assert preview.status_code == 200
    conf_id = preview.json()["confirmation_id"]

    # 26. Place order
    placed = client.post("/api/orders", headers=headers_a, json={"confirmation_id": conf_id})
    assert placed.status_code == 201
    order = placed.json()
    order_id = order["id"]
    assert order["status"] == "PLACED"
    assert order["subtotal"] == 686
    assert order["items"][0]["unit_price"] == 343

    # Replay confirmation rejected
    assert client.post("/api/orders", headers=headers_a, json={"confirmation_id": conf_id}).status_code == 400

    # 27. Mutating catalog dish price afterward must NOT alter placed order snapshot
    seeded_mock_db[CollectionName.DISHES.value].update_one({"id": "D0001"}, {"$set": {"price": 999}})
    tracked = client.get(f"/api/orders/{order_id}", headers=headers_a).json()
    assert tracked["items"][0]["unit_price"] == 343
    assert tracked["subtotal"] == 686

    # 31. Cross-user order access prevented
    assert client.get("/api/orders", headers=headers_b).json()["orders"] == []
    assert client.get(f"/api/orders/{order_id}", headers=headers_b).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers_b).status_code == 403

    # 29 & 32. Order lifecycle transitions + duplicate transition prevention
    sim = OrderSimulatorService(order_repo=OrderRepository(seeded_mock_db), settings=commerce_settings)
    s1 = sim.advance_order(order_id, expected_from_status=OrderStatus.PLACED)
    assert s1.status == OrderStatus.ACCEPTED

    # Duplicate transition with stale expected_from_status fails
    with pytest.raises(Exception):
        sim.advance_order(order_id, expected_from_status=OrderStatus.PLACED)

    s2 = sim.advance_order(order_id)
    assert s2.status == OrderStatus.PREPARING

    # 30a. Cancellation permitted before OUT_FOR_DELIVERY (in PREPARING)
    cancelled = client.post(
        f"/api/orders/{order_id}/cancel",
        headers=headers_a,
        json={"reason": "Changed plans"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["cancellation_reason"] == "Changed plans"

    # Cannot cancel twice or advance cancelled order
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers_a).status_code == 409
    with pytest.raises(Exception):
        sim.advance_order(order_id)

    # 30b. Order in OUT_FOR_DELIVERY or DELIVERED rejects cancellation (409)
    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0005", "quantity": 1}).status_code == 200
    conf2 = client.post("/api/orders/preview", headers=headers_a).json()["confirmation_id"]
    order2_id = client.post("/api/orders", headers=headers_a, json={"confirmation_id": conf2}).json()["id"]

    for expected in (OrderStatus.ACCEPTED, OrderStatus.PREPARING, OrderStatus.OUT_FOR_DELIVERY):
        res_step = sim.advance_order(order2_id)
        assert res_step.status == expected

    assert client.post(f"/api/orders/{order2_id}/cancel", headers=headers_a).status_code == 409
    delivered = sim.advance_order(order2_id)
    assert delivered.status == OrderStatus.DELIVERED
    assert client.post(f"/api/orders/{order2_id}/cancel", headers=headers_a).status_code == 409

    # Terminal DELIVERED cannot advance again
    with pytest.raises(Exception):
        sim.advance_order(order2_id)

    # 32b. Batch due simulator (`advance_due_orders`) respects interval
    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0006", "quantity": 1}).status_code == 200
    conf3 = client.post("/api/orders/preview", headers=headers_a).json()["confirmation_id"]
    order3_id = client.post("/api/orders", headers=headers_a, json={"confirmation_id": conf3}).json()["id"]

    future = datetime.now(timezone.utc) + timedelta(seconds=30)
    due = sim.advance_due_orders(step_seconds=15, now=future)
    assert any(o.id == order3_id and o.status == OrderStatus.ACCEPTED for o in due)
