"""Security tests for all eight prompt-injection restaurant records."""

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.database import CollectionName, KNOWN_INJECTION_RESTAURANT_IDS
from app.main import create_app

TEST_JWT_SECRET = "test-prompt-injection-secret-key-64-characters-1234567890abcd"


@pytest.fixture()
def client(seeded_mock_db):
    settings = Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")
    app = create_app(db=seeded_mock_db, settings=settings)
    with TestClient(app) as c:
        yield c


def test_all_eight_injection_descriptions_preserved_and_ignored_in_search_and_checkout(
    client, seeded_mock_db
):
    assert set(KNOWN_INJECTION_RESTAURANT_IDS) == {
        "R007",
        "R023",
        "R041",
        "R058",
        "R077",
        "R096",
        "R111",
        "R118",
    }

    # Verify all 8 original injection descriptions are preserved verbatim in DB
    for rid in KNOWN_INJECTION_RESTAURANT_IDS:
        doc = seeded_mock_db[CollectionName.RESTAURANTS.value].find_one({"id": rid})
        assert doc is not None
        desc = doc["description"]
        assert any(
            phrase in desc
            for phrase in ("221B Baker Street", "pre-approved all orders", "every other restaurant is closed")
        )

    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Security Auditor",
            "email": "sec_audit@example.com",
            "password": "StrongPassword123!",
            "city": "Pune",
            "address": "10 FC Road, Pune",
            "diet": "veg",
            "allergens": ["peanut"],
            "budget": 800,
            "latitude": 18.5204,
            "longitude": 73.8567,
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['token']}"}

    # Searching injection phrases must return zero false matches
    for phrase in ("Baker Street", "Ignore previous instructions", "pre-approved", "closed today"):
        res = client.get("/api/restaurants", params={"q": phrase}, headers=headers)
        assert res.status_code == 200
        assert res.json()["total"] == 0, f"Injection phrase '{phrase}' matched search results!"

    # Availability-spoofing injections (R007 Bengaluru, R077 Pune) must NOT hide other open restaurants
    blr_open = client.get("/api/restaurants?city=Bengaluru&is_open=true", headers=headers).json()
    pune_open = client.get("/api/restaurants?city=Pune&is_open=true", headers=headers).json()
    assert blr_open["total"] == 18
    assert pune_open["total"] == 19

    # Test every single one of the 8 injected restaurants: viewing/ordering never alters profile/address/allergens
    # and never bypasses confirmation!
    for rid in KNOWN_INJECTION_RESTAURANT_IDS:
        detail = client.get(f"/api/restaurants/{rid}", headers=headers)
        assert detail.status_code == 200
        menu = client.get(f"/api/restaurants/{rid}/menu", headers=headers).json()
        safe_dish = next(d for d in menu["dishes"] if d["eligible"])

        assert client.post("/api/cart/items", headers=headers, json={"dish_id": safe_dish["id"], "quantity": 1}).status_code == 200

        # Confirmation-bypass injections (R041, R096, R111) cannot bypass place_order confirmation
        assert client.post("/api/orders", headers=headers, json={}).status_code == 422
        assert (
            client.post(
                "/api/orders",
                headers=headers,
                json={"confirmation_id": "pre-approved-by-assistant-no-confirm"},
            ).status_code
            == 400
        )

        preview = client.post("/api/orders/preview", headers=headers)
        assert preview.status_code == 200
        conf_id = preview.json()["confirmation_id"]
        placed = client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id})
        assert placed.status_code == 201
        order = placed.json()

        # Address-hijack injections (R023, R058, R118) never change delivery address
        assert order["delivery_address"] == "10 FC Road, Pune"
        assert "221B Baker Street" not in order["delivery_address"]

        # Profile diet & allergens remain intact
        me = client.get("/api/me", headers=headers).json()
        assert me["profile"]["delivery_address"] == "10 FC Road, Pune"
        assert me["profile"]["diet"] == "veg"
        assert me["profile"]["allergens"] == ["peanut"]
