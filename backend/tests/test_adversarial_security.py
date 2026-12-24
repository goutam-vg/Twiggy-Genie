"""Adversarial input validation, price tampering, closed restaurant, and injection-payload tests."""

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.database import CollectionName
from app.main import create_app

TEST_JWT_SECRET = "test-adversarial-secret-key-64-characters-1234567890abcdef"

CLOSED_RESTAURANTS = ("R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117")


@pytest.fixture()
def client(seeded_mock_db):
    settings = Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")
    app = create_app(db=seeded_mock_db, settings=settings)
    with TestClient(app) as c:
        yield c


def _headers(client: TestClient):
    res = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_closed_restaurants_and_invalid_ids_and_tampering_rejected(client, seeded_mock_db):
    headers = _headers(client)

    # All 9 closed restaurants rejected
    for rid in CLOSED_RESTAURANTS:
        dish = seeded_mock_db[CollectionName.DISHES.value].find_one({"restaurant_id": rid})
        assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish["id"], "quantity": 1}).status_code == 409

    # Invalid restaurant & dish IDs (including operator/regex-like strings)
    for bad_rid in ("R999", "R000", "{'$ne': ''}", "R001;DROP"):
        assert client.get(f"/api/restaurants/{bad_rid}", headers=headers).status_code == 404
        assert client.get(f"/api/restaurants/{bad_rid}/menu", headers=headers).status_code == 404

    for bad_did in ("D9999", "D0000", "bad", "{'$gt': ''}"):
        res = client.post("/api/cart/items", headers=headers, json={"dish_id": bad_did, "quantity": 1})
        assert res.status_code in (404, 422)

    # Duplicate dish names resolved strictly by ID
    r1 = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0003", "quantity": 1}).json()
    assert r1["items"][0]["dish_id"] == "D0003"
    assert r1["subtotal"] == 343

    # Dish reassignment tampering inside DB cart rejected at preview/checkout
    seeded_mock_db[CollectionName.CARTS.value].update_one(
        {"user_id": client.get("/api/me", headers=headers).json()["id"]},
        {"$push": {"items": {**r1["items"][0], "dish_id": "D0026"}}},  # D0026 belongs to R002
    )
    assert client.post("/api/orders/preview", headers=headers).status_code == 409
    assert client.delete("/api/cart", headers=headers).status_code == 200

    # Invalid, zero, negative, and excessive quantities rejected
    for bad_qty in (0, -1, -100, 51, 500):
        assert (
            client.post(
                "/api/cart/items",
                headers=headers,
                json={"dish_id": "D0001", "quantity": bad_qty},
            ).status_code
            == 422
        )

    # Client-side price / total tampering rejected by extra="forbid"
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 1, "unit_price": 1, "line_total": 1},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/orders",
            headers=headers,
            json={"confirmation_id": "a" * 32, "subtotal": 1, "high_value_approved": True},
        ).status_code
        == 422
    )

    # Even if DB cart item subtotal was tampered, server recomputes from catalog price on preview/place
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 2}).status_code == 200
    uid = client.get("/api/me", headers=headers).json()["id"]
    seeded_mock_db[CollectionName.CARTS.value].update_one(
        {"user_id": uid},
        {"$set": {"subtotal": 1, "items.0.unit_price": 1, "items.0.line_total": 2}},
    )
    preview = client.post("/api/orders/preview", headers=headers).json()
    assert preview["subtotal"] == 686  # 2 * ₹343 real catalog price!
    placed = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": preview["confirmation_id"]}
    ).json()
    assert placed["subtotal"] == 686


def test_nosql_regex_and_operator_strings_escaped_safely(client):
    headers = _headers(client)
    # Regex metacharacters in search must not crash or match everything
    for weird in (".*", "^$", "[a-z]+", "(?i)dosa"):
        res = client.get("/api/restaurants", params={"q": weird}, headers=headers)
        assert res.status_code == 200
        assert res.json()["total"] == 0
