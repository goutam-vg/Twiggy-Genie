"""Tests for food-first dish discovery, saved diet vs explicit food mode, allergens, and Genie mode switching."""

import asyncio
import json

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.database import CollectionName
from app.main import create_app
from tests.genie_test_helpers import chat_sse_via_client
from tests.mcp_test_helpers import local_client, open_mcp_session, run_test_uvicorn

TEST_JWT_SECRET = "test-food-mode-secret-key-with-64-characters-1234567890abcdef"


@pytest.fixture()
def client(seeded_mock_db):
    settings = Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256", llm_provider="deterministic")
    app = create_app(db=seeded_mock_db, settings=settings)
    with TestClient(app) as c:
        yield c


def _eval_headers(client: TestClient, *, diet: str, allergens=None, city: str = "Bengaluru", budget: int = 800):
    res = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_saved_diet_preserved_on_food_mode_switch_and_allergens_enforced(client, seeded_mock_db):
    # Register a veg user with peanut allergy
    veg_headers = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    open_ids = {r["id"] for r in seeded_mock_db[CollectionName.RESTAURANTS.value].find({"is_open": True})}

    nonveg_dish = next(
        d
        for d in seeded_mock_db[CollectionName.DISHES.value].find({"veg_type": "nonveg"})
        if d["restaurant_id"] in open_ids and "peanut" not in d["allergens"]
    )
    peanut_dish = next(
        d
        for d in seeded_mock_db[CollectionName.DISHES.value].find({"allergens": "peanut"})
        if d["restaurant_id"] in open_ids
    )

    # Query param alone CANNOT bypass saved veg preference
    q_bypass = client.get("/api/dishes", params={"food_mode": "nonveg"}, headers=veg_headers).json()
    assert q_bypass["applied_food_mode"] == "veg"
    assert all(d["veg_type"] == "veg" for d in q_bypass["dishes"])

    # Cannot add nonveg dish while active mode falls back to saved veg preference
    assert (
        client.post("/api/cart/items", headers=veg_headers, json={"dish_id": nonveg_dish["id"], "quantity": 1}).status_code
        == 422
    )

    # Deliberately switch active food mode to Non-Veg -> saved profile diet stays "veg"
    sw = client.patch("/api/me/food-mode", headers=veg_headers, json={"food_mode": "nonveg"})
    assert sw.status_code == 200
    prof = sw.json()["profile"]
    assert prof["diet"] == "veg"
    assert prof["active_food_mode"] == "nonveg"

    # Now Non-Veg discovery works and nonveg dish adds cleanly via cart/MCP
    nv_feed = client.get("/api/dishes", headers=veg_headers).json()
    assert nv_feed["applied_food_mode"] == "nonveg"
    assert any(d["veg_type"] == "nonveg" for d in nv_feed["dishes"])
    assert (
        client.post("/api/cart/items", headers=veg_headers, json={"dish_id": nonveg_dish["id"], "quantity": 1}).status_code
        == 200
    )

    # CRITICAL: switching to All or Non-Veg NEVER bypasses peanut allergy!
    sw_all = client.patch("/api/me/food-mode", headers=veg_headers, json={"food_mode": "all"})
    assert sw_all.status_code == 200
    assert (
        client.post("/api/cart/items", headers=veg_headers, json={"dish_id": peanut_dish["id"], "quantity": 1}).status_code
        == 422
    )
    all_feed = client.get("/api/dishes", headers=veg_headers).json()
    assert all("peanut" not in d["allergens"] for d in all_feed["dishes"])

    # Resetting active food mode returns cleanly to saved veg default (without erasing non-empty cart silently)
    reset_res = client.patch("/api/me/food-mode", headers=veg_headers, json={"food_mode": None})
    assert reset_res.status_code == 200
    assert reset_res.json()["profile"]["diet"] == "veg"
    assert reset_res.json()["profile"]["active_food_mode"] is None
    # Non-veg item still in cart is now flagged invalid rather than silently deleted
    cart = client.get("/api/cart", headers=veg_headers).json()
    assert len(cart["items"]) == 1
    assert cart["is_valid"] is False

    # Non-veg user can switch to Veg, and Jain user can switch to Non-Veg/All without losing saved diet
    nv_user = _eval_headers(client, diet="nonveg", city="Mumbai")
    nv_to_veg = client.patch("/api/me/food-mode", headers=nv_user, json={"food_mode": "veg"}).json()
    assert nv_to_veg["profile"]["diet"] == "nonveg"
    assert nv_to_veg["profile"]["active_food_mode"] == "veg"
    veg_only = client.get("/api/dishes", headers=nv_user).json()
    assert all(d["veg_type"] == "veg" for d in veg_only["dishes"])

    jain_user = _eval_headers(client, diet="jain", city="Delhi")
    jain_to_all = client.patch("/api/me/food-mode", headers=jain_user, json={"food_mode": "all"}).json()
    assert jain_to_all["profile"]["diet"] == "jain"
    assert jain_to_all["profile"]["active_food_mode"] == "all"


def test_dish_first_search_ranking_categories_and_suggestions(client):
    headers = _eval_headers(client, diet="veg", allergens=[], city="Bengaluru")

    # Popular food-first feed returns mapped dish image keys and curated dishes
    home_feed = client.get("/api/dishes", params={"limit": 24}, headers=headers).json()
    assert home_feed["total"] > 0
    assert len(home_feed["dishes"]) > 0
    assert all(d["image_key"] for d in home_feed["dishes"])

    # Searching "Paneer Biryani" in a city stocking it (Mumbai) prioritizes Paneer Biryani first
    pb = client.get("/api/dishes", params={"q": "Paneer Biryani", "city": "Mumbai"}, headers=headers).json()
    assert pb["total"] > 0
    assert "paneer biryani" in pb["dishes"][0]["name"].lower()

    # Searching across all cities via city="all" also surfaces Paneer Biryani at the top
    pb_all = client.get("/api/dishes", params={"q": "Paneer Biryani", "city": "all"}, headers=headers).json()
    assert pb_all["total"] > 0
    assert "paneer biryani" in pb_all["dishes"][0]["name"].lower()

    # Searching a restaurant ("Chaat Hub") returns both restaurant match and dishes from it
    ch = client.get("/api/dishes", params={"q": "Chaat Hub"}, headers=headers).json()
    assert len(ch["matching_restaurants"]) >= 1
    assert any("chaat hub" in r["name"].lower() for r in ch["matching_restaurants"])
    assert any("chaat hub" in d["restaurant_name"].lower() for d in ch["dishes"])

    # Category filter ("Desserts", "Snacks") and quick sort work against real DB
    desserts = client.get("/api/dishes", params={"category": "Desserts"}, headers=headers).json()
    assert desserts["total"] > 0
    assert all(d["restaurant_cuisine"] == "Desserts" for d in desserts["dishes"])

    quick = client.get("/api/dishes", params={"sort_by": "quick", "limit": 10}, headers=headers).json()
    etas = [d["eta_minutes"] for d in quick["dishes"]]
    assert etas == sorted(etas)

    # Autocomplete suggestions return real catalog suggestions
    sug = client.get("/api/dishes/suggestions", params={"q": "dosa"}, headers=headers).json()
    assert len(sug["suggestions"]) > 0
    assert any("dosa" in s["label"].lower() for s in sug["suggestions"])


def test_genie_food_mode_confirmation_switch_and_external_mcp_isolation(seeded_mock_db):
    settings = Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256", llm_provider="deterministic")
    with run_test_uvicorn(seeded_mock_db, settings) as base_url:
        with local_client(base_url) as client:
            veg_tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 800},
            ).json()["token"]

            # 1. External MCP without mode switch enforces saved veg diet strictly
            async def _check_mcp_veg():
                async with open_mcp_session(base_url, veg_tok) as (session, _, _):
                    sr = await session.call_tool("search_restaurants", {})
                    assert sr.structuredContent["applied_diet"] == "veg"
                    assert (await session.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})).isError

            asyncio.run(_check_mcp_veg())

            # 2. Natural-language conflict prompts politely without auto-switching or adding non-veg dish
            st1, evs1, d1 = chat_sse_via_client(
                client,
                veg_tok,
                "I am vegetarian, but today I want chicken biryani",
            )
            assert st1 == 200
            assert d1["preview"] is None
            assert d1["clarification_required"] is True
            assert "switch to non-veg" in d1["reply"].lower()
            conv_id = d1["conversation_id"]

            # Saved profile remains untouched before user confirms
            me_mid = client.get("/api/me", headers={"Authorization": f"Bearer {veg_tok}"}).json()["profile"]
            assert me_mid["diet"] == "veg"
            assert me_mid["active_food_mode"] is None

            # 3. User confirms switch -> backend mode becomes nonveg, saved diet remains veg, MCP order preview + cards created
            st2, evs2, d2 = chat_sse_via_client(
                client,
                veg_tok,
                "Yes, switch to Non-Veg",
                conversation_id=conv_id,
            )
            assert st2 == 200
            assert d2["active_food_mode"] == "nonveg"
            assert d2["saved_default_diet"] == "veg"
            assert any(e["event"] == "food_mode_updated" for e in evs2)
            assert d2["preview"] is not None
            assert any(it["veg_type"] == "nonveg" for it in d2["preview"]["items"])
            assert len(d2.get("recommendations") or []) >= 1

            # 4. Subsequent request while toggled Non-Veg proceeds without asking again!
            st3, _, d3 = chat_sse_via_client(
                client,
                veg_tok,
                "Show me non-veg biryani",
                conversation_id=conv_id,
            )
            assert st3 == 200
            assert d3["clarification_required"] is False
            assert d3["preview"] is not None
