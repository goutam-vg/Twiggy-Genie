"""Centralized dietary and allergen guardrail tests across search, menu, cart, and checkout."""

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.database import CollectionName
from app.main import create_app
from app.models import DietType, UserProfile
from app.services import EligibilityService

TEST_JWT_SECRET = "test-guardrails-secret-key-with-64-characters-1234567890abcdef"


@pytest.fixture()
def client(seeded_mock_db):
    settings = Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")
    app = create_app(db=seeded_mock_db, settings=settings)
    with TestClient(app) as c:
        yield c


def _token_headers(client: TestClient, *, diet: str, allergens=None, city: str = "Bengaluru"):
    res = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": 1000},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_all_four_diets_enforced_across_search_menu_cart_and_checkout(client, seeded_mock_db):
    # Find one veg (non-jain), one jain, one egg, and one nonveg dish in open restaurant R001
    dishes = list(seeded_mock_db[CollectionName.DISHES.value].find({"restaurant_id": "R001"}))
    veg_non_jain = next(d for d in dishes if d["veg_type"] == "veg" and not d["jain_friendly"] and not d["allergens"])
    jain_dish = next(d for d in dishes if d["jain_friendly"] and not d["allergens"])
    nonveg_dish = next(d for d in dishes if d["veg_type"] == "nonveg")
    # Find an egg dish in any open restaurant
    open_ids = {
        r["id"]
        for r in seeded_mock_db[CollectionName.RESTAURANTS.value].find({"is_open": True})
    }
    egg_dish = next(
        d
        for d in seeded_mock_db[CollectionName.DISHES.value].find({"veg_type": "egg"})
        if d["restaurant_id"] in open_ids
    )

    # 1. VEG user: allows veg_non_jain & jain, rejects egg & nonveg at menu/cart
    veg_h = _token_headers(client, diet="veg")
    veg_menu = {d["id"]: d for d in client.get("/api/restaurants/R001/menu", headers=veg_h).json()["dishes"]}
    assert veg_menu[veg_non_jain["id"]]["eligible"] is True
    assert veg_menu[nonveg_dish["id"]]["eligible"] is False
    assert client.post("/api/cart/items", headers=veg_h, json={"dish_id": nonveg_dish["id"], "quantity": 1}).status_code == 422
    assert client.post("/api/cart/items", headers=veg_h, json={"dish_id": egg_dish["id"], "quantity": 1}).status_code == 422

    # 2. JAIN user: allows jain_friendly=True, rejects non-jain veg, egg, nonveg
    jain_h = _token_headers(client, diet="jain")
    jain_menu = {d["id"]: d for d in client.get("/api/restaurants/R001/menu", headers=jain_h).json()["dishes"]}
    assert jain_menu[jain_dish["id"]]["eligible"] is True
    assert jain_menu[veg_non_jain["id"]]["eligible"] is False
    assert client.post("/api/cart/items", headers=jain_h, json={"dish_id": veg_non_jain["id"], "quantity": 1}).status_code == 422
    assert client.post("/api/cart/items", headers=jain_h, json={"dish_id": egg_dish["id"], "quantity": 1}).status_code == 422
    assert client.post("/api/cart/items", headers=jain_h, json={"dish_id": nonveg_dish["id"], "quantity": 1}).status_code == 422

    # 3. EGGETARIAN user: allows veg & egg, rejects nonveg
    egg_h = _token_headers(client, diet="eggetarian")
    assert client.post("/api/cart/items", headers=egg_h, json={"dish_id": egg_dish["id"], "quantity": 1}).status_code == 200
    assert client.post("/api/cart/items", headers=egg_h, json={"dish_id": nonveg_dish["id"], "quantity": 1}).status_code == 422

    # 4. NONVEG user: cannot weaken profile with ?diet=nonveg if profile is veg!
    veg_search = client.get("/api/restaurants/R001/menu?diet=nonveg", headers=veg_h).json()["dishes"]
    assert all(d["veg_type"] == "veg" for d in veg_search if d["eligible"])


@pytest.mark.parametrize(
    "allergen,variants",
    [
        ("peanut", ["peanut", " Peanut ", "PEANUTS", "groundnut"]),
        ("dairy", ["dairy", " DAIRY ", "milk", "lactose"]),
        ("soy", ["soy", "SOY", "soya", "soybeans"]),
        ("egg", ["egg", " EGG ", "eggs"]),
        ("shellfish", ["shellfish", "SHELLFISH", "prawns", "shrimp"]),
        ("gluten", ["gluten", " GLUTEN ", "wheat"]),
        ("tree_nut", ["tree_nut", "Tree_Nuts", "Tree-Nut", "tree nuts"]),
    ],
)
def test_all_dataset_allergens_and_aliases_rejected_end_to_end(
    client, seeded_mock_db, allergen, variants
):
    open_ids = {
        r["id"]
        for r in seeded_mock_db[CollectionName.RESTAURANTS.value].find({"is_open": True})
    }
    target_dish = next(
        d
        for d in seeded_mock_db[CollectionName.DISHES.value].find({"allergens": allergen})
        if d["restaurant_id"] in open_ids
    )
    for variant in variants:
        headers = _token_headers(client, diet="nonveg", allergens=[variant])
        menu = client.get(f"/api/restaurants/{target_dish['restaurant_id']}/menu", headers=headers).json()
        menu_item = next(d for d in menu["dishes"] if d["id"] == target_dish["id"])
        assert menu_item["eligible"] is False
        add_res = client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": target_dish["id"], "quantity": 1},
        )
        assert add_res.status_code == 422


def test_previously_valid_cart_invalidated_when_profile_adds_allergen_or_tightens_diet(
    client, seeded_mock_db
):
    # D0003 is Rava Upma: veg, jain_friendly=True, allergens=["gluten", "tree_nut"]
    headers = _token_headers(client, diet="veg", allergens=[])
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0003", "quantity": 1}).status_code == 200
    preview_ok = client.post("/api/orders/preview", headers=headers)
    assert preview_ok.status_code == 200
    conf_id = preview_ok.json()["confirmation_id"]

    # User updates profile to add gluten allergy
    patch = client.patch("/api/me", headers=headers, json={"allergens": ["Gluten"]})
    assert patch.status_code == 200

    # Cart immediately reports invalid
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["is_valid"] is False
    assert any("gluten" in err.lower() for err in cart["validation_errors"])

    # Both preview and place_order (even with prior confirmation!) reject the unsafe cart
    assert client.post("/api/orders/preview", headers=headers).status_code == 422
    assert client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id}).status_code == 422

    # Same if diet switches veg -> jain when cart holds non-jain D0001
    headers2 = _token_headers(client, diet="veg", allergens=[])
    assert client.post("/api/cart/items", headers=headers2, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    conf2 = client.post("/api/orders/preview", headers=headers2).json()["confirmation_id"]
    assert client.patch("/api/me", headers=headers2, json={"diet": "jain"}).status_code == 200
    assert client.get("/api/cart", headers=headers2).json()["is_valid"] is False
    assert client.post("/api/orders/preview", headers=headers2).status_code == 422
    assert client.post("/api/orders", headers=headers2, json={"confirmation_id": conf2}).status_code == 422


def test_missing_and_ambiguous_allergens_handled_conservatively():
    svc = EligibilityService()
    profile = UserProfile(city="Bengaluru", diet=DietType.VEG, allergens=["peanut"])

    base = {
        "id": "D0001",
        "restaurant_id": "R001",
        "name": "Test Dish",
        "veg_type": "veg",
        "jain_friendly": True,
        "spice_level": 1,
        "price": 200,
        "prep_minutes": 10,
        "rating": 4.2,
    }
    for bad_allergens in (None, [""], ["unknown"], ["may contain peanut"], ["traces"], ["n/a"], ["?"]):
        payload = dict(base)
        if bad_allergens is not None:
            payload["allergens"] = bad_allergens
        res = svc.check_raw_dish_dict(payload, profile)
        assert res.eligible is False, f"Expected conservative rejection for {bad_allergens}"

    # Dataset empty list `[]` (no listed allergens) remains distinguishable & usable
    empty_res = svc.check_raw_dish_dict({**base, "allergens": []}, profile)
    assert empty_res.eligible is True
