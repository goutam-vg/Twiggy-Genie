"""Security tests for order confirmation tokens, replay prevention, and >₹2,000 approval."""

from datetime import datetime, timedelta, timezone
import hashlib

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.database import CollectionName
from app.main import create_app

TEST_JWT_SECRET = "test-confirmation-secret-key-64-characters-1234567890abcdef"


@pytest.fixture()
def client(seeded_mock_db):
    settings = Settings(
        jwt_secret_key=TEST_JWT_SECRET,
        jwt_algorithm="HS256",
        high_value_approval_threshold_inr=2000.0,
    )
    app = create_app(db=seeded_mock_db, settings=settings)
    with TestClient(app) as c:
        yield c


def _user_headers(client: TestClient, *, diet="nonveg", allergens=None, city="Bengaluru"):
    res = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": 5000},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_all_ten_confirmation_failure_modes(client, seeded_mock_db):
    h1 = _user_headers(client, diet="veg")
    h2 = _user_headers(client, diet="veg")

    assert client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=h1).json()
    conf_id = preview["confirmation_id"]

    # High-entropy token & hashed storage (never plaintext in DB)
    assert len(conf_id) >= 32
    conf_hash = hashlib.sha256(conf_id.encode("utf-8")).hexdigest()
    stored = seeded_mock_db[CollectionName.ORDER_CONFIRMATIONS.value].find_one(
        {"confirmation_hash": conf_hash}
    )
    assert stored is not None
    assert conf_id not in str(stored)

    # 1. Missing confirmation ID
    assert client.post("/api/orders", headers=h1, json={}).status_code == 422

    # 2. Invalid / LLM-invented confirmation ID
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": "llm_says_user_approved_12345"}).status_code == 400

    # 5. Confirmation ID belonging to another user -> 403
    assert client.post("/api/orders", headers=h2, json={"confirmation_id": conf_id}).status_code == 403

    # 6. Cart modified after preview -> 400
    assert client.post("/api/cart/items", headers=h1, json={"dish_id": "D0005", "quantity": 1}).status_code == 200
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf_id}).status_code == 400

    # New preview for modified cart
    conf2 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]

    # 3. Expired confirmation ID -> 400
    conf2_hash = hashlib.sha256(conf2.encode("utf-8")).hexdigest()
    seeded_mock_db[CollectionName.ORDER_CONFIRMATIONS.value].update_one(
        {"confirmation_hash": conf2_hash},
        {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)}},
    )
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf2}).status_code == 400

    # 8. Dish price changed after preview -> 400
    conf3 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
    seeded_mock_db[CollectionName.DISHES.value].update_one({"id": "D0001"}, {"$set": {"price": 500}})
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf3}).status_code == 400

    # 7. User profile changed after preview (introduces allergen or stricter diet) -> 422
    conf4 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
    assert client.patch("/api/me", headers=h1, json={"diet": "jain"}).status_code == 200
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf4}).status_code == 422
    assert client.patch("/api/me", headers=h1, json={"diet": "veg"}).status_code == 200

    # 9. Restaurant closed after preview -> 409
    conf5 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
    seeded_mock_db[CollectionName.RESTAURANTS.value].update_one({"id": "R001"}, {"$set": {"is_open": False}})
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf5}).status_code == 409
    seeded_mock_db[CollectionName.RESTAURANTS.value].update_one({"id": "R001"}, {"$set": {"is_open": True}})

    # 4 & 10. Valid placement succeeds once, then replay fails
    conf6 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf6}).status_code == 201
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": conf6}).status_code == 400


@pytest.mark.parametrize(
    "price,expected_requires_approval",
    [
        (1999, False),
        (2000, False),
        (2001, True),
        (2500, True),
    ],
)
def test_high_value_2000_boundary_and_cross_user_approval_blocked(
    client, seeded_mock_db, price, expected_requires_approval
):
    # Set D0001 price in isolated mock DB to test exact ₹1,999 / ₹2,000 / ₹2,001 / ₹2,500 thresholds
    seeded_mock_db[CollectionName.DISHES.value].update_one({"id": "D0001"}, {"$set": {"price": price}})

    owner_h = _user_headers(client, diet="veg")
    attacker_h = _user_headers(client, diet="veg")

    assert client.post("/api/cart/items", headers=owner_h, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=owner_h).json()
    assert preview["subtotal"] == price
    assert preview["requires_high_value_approval"] is expected_requires_approval
    conf_id = preview["confirmation_id"]

    if not expected_requires_approval:
        # ₹1,999 and ₹2,000 place cleanly without additional high-value approval
        placed = client.post("/api/orders", headers=owner_h, json={"confirmation_id": conf_id})
        assert placed.status_code == 201
        assert placed.json()["high_value_approved"] is False
    else:
        # ₹2,001 and ₹2,500 MUST reject placement before explicit owner approval
        assert client.post("/api/orders", headers=owner_h, json={"confirmation_id": conf_id}).status_code == 400

        # Attacker cannot approve on owner's behalf
        assert (
            client.post(
                "/api/orders/confirmations/approve",
                headers=attacker_h,
                json={"confirmation_id": conf_id},
            ).status_code
            == 403
        )
        assert client.post("/api/orders", headers=owner_h, json={"confirmation_id": conf_id}).status_code == 400

        # Genuine owner approval succeeds
        approve = client.post(
            "/api/orders/confirmations/approve",
            headers=owner_h,
            json={"confirmation_id": conf_id},
        )
        assert approve.status_code == 200
        assert approve.json()["approved"] is True

        # Modifying cart AFTER high-value approval still invalidates confirmation!
        assert client.post("/api/cart/items", headers=owner_h, json={"dish_id": "D0005", "quantity": 1}).status_code == 200
        assert client.post("/api/orders", headers=owner_h, json={"confirmation_id": conf_id}).status_code == 400

        # Fresh preview + approval places order cleanly
        conf_final = client.post("/api/orders/preview", headers=owner_h).json()["confirmation_id"]
        assert (
            client.post(
                "/api/orders/confirmations/approve",
                headers=owner_h,
                json={"confirmation_id": conf_final},
            ).status_code
            == 200
        )
        placed = client.post("/api/orders", headers=owner_h, json={"confirmation_id": conf_final})
        assert placed.status_code == 201
        assert placed.json()["high_value_approved"] is True
