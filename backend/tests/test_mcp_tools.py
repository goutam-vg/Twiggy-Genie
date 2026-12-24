"""Tests for all eight individual MCP tools over real Streamable HTTP."""

import asyncio

import pytest

from app.core.config import Settings
from app.database import CollectionName
from tests.mcp_test_helpers import local_client, open_mcp_session, run_test_uvicorn

TEST_JWT_SECRET = "test-mcp-tools-secret-key-with-64-characters-1234567890abcdef"


@pytest.fixture()
def mcp_settings() -> Settings:
    return Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")


def test_all_eight_mcp_tools_validation_and_structured_outputs(seeded_mock_db, mcp_settings):
    with run_test_uvicorn(seeded_mock_db, mcp_settings) as base_url:
        with local_client(base_url) as client:
            token = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]

        async def _run():
            async with open_mcp_session(base_url, token) as (session, _, _):
                # 1. search_restaurants defaults to user city (Bengaluru) and open restaurants (18)
                sr = await session.call_tool("search_restaurants", {"max_price": 350, "max_eta_minutes": 40})
                assert not sr.isError
                sr_data = sr.structuredContent
                assert sr_data["city_searched"] == "Bengaluru"
                assert sr_data["applied_diet"] == "veg"
                assert sr_data["applied_allergens"] == ["peanut"]
                assert sr_data["total"] > 0
                assert all(r["city"] == "Bengaluru" and r["is_open"] for r in sr_data["restaurants"])

                # 2. get_menu returns dish_id and resolves duplicate dish names (D0003 vs D0004)
                gm = await session.call_tool("get_menu", {"restaurant_id": "R001"})
                assert not gm.isError
                dishes_by_id = {d["dish_id"]: d for d in gm.structuredContent["dishes"]}
                assert len(dishes_by_id) == 25
                assert dishes_by_id["D0003"]["name"] == dishes_by_id["D0004"]["name"] == "Rava Upma"
                assert dishes_by_id["D0003"]["price"] == 343
                assert dishes_by_id["D0004"]["price"] == 286
                assert dishes_by_id["D0013"]["spice_level"] == 0
                assert dishes_by_id["D0010"]["eligible"] is False  # peanut allergen
                assert dishes_by_id["D0002"]["eligible"] is False  # nonveg

                # track_order when user has zero orders returns tool error
                no_orders = await session.call_tool("track_order", {})
                assert no_orders.isError

                # 3. add_to_cart rejects ineligible, closed, invalid IDs, and invalid quantities
                assert (await session.call_tool("add_to_cart", {"dish_id": "D0010", "quantity": 1})).isError
                assert (await session.call_tool("add_to_cart", {"dish_id": "D9999", "quantity": 1})).isError
                assert (await session.call_tool("add_to_cart", {"dish_id": "D0004", "quantity": 0})).isError
                r013_dish = seeded_mock_db[CollectionName.DISHES.value].find_one({"restaurant_id": "R013"})
                assert (await session.call_tool("add_to_cart", {"dish_id": r013_dish["id"], "quantity": 1})).isError

                # Valid add_to_cart on D0004
                added = await session.call_tool("add_to_cart", {"dish_id": "D0004", "quantity": 1})
                assert not added.isError
                assert added.structuredContent["subtotal"] == 286
                assert added.structuredContent["version"] == 2

                # Different restaurant without clear_existing=True rejected
                assert (await session.call_tool("add_to_cart", {"dish_id": "D0451", "quantity": 1})).isError

                # 4. view_cart reflects persisted server cart
                vc = await session.call_tool("view_cart", {})
                assert not vc.isError
                assert vc.structuredContent["items"][0]["dish_id"] == "D0004"
                assert vc.structuredContent["is_valid"] is True

                # 5. preview_order returns confirmation_id without creating order
                pv = await session.call_tool("preview_order", {})
                assert not pv.isError
                conf_id = pv.structuredContent["confirmation_id"]
                assert len(conf_id) >= 16
                assert pv.structuredContent["requires_high_value_approval"] is False

                # 6. place_order succeeds with valid confirmation_id
                po = await session.call_tool("place_order", {"confirmation_id": conf_id})
                assert not po.isError
                order_id = po.structuredContent["id"]
                assert po.structuredContent["status"] == "PLACED"

                # 7. track_order works both with order_id and without order_id
                to_auto = await session.call_tool("track_order", {})
                assert not to_auto.isError
                assert to_auto.structuredContent["id"] == order_id

                to_exact = await session.call_tool("track_order", {"order_id": order_id})
                assert not to_exact.isError
                assert to_exact.structuredContent["id"] == order_id

                # 8. cancel_order cancels PLACED order
                co = await session.call_tool("cancel_order", {"order_id": order_id, "reason": "MCP test"})
                assert not co.isError
                assert co.structuredContent["status"] == "CANCELLED"

        asyncio.run(_run())
