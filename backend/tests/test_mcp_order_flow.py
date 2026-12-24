"""End-to-end MCP ordering journeys and security edge-case tests over Streamable HTTP."""

import asyncio

import pytest

from app.core.config import Settings
from app.database import CollectionName, KNOWN_INJECTION_RESTAURANT_IDS
from app.models import OrderStatus
from app.repositories import OrderRepository
from app.services import OrderSimulatorService
from tests.mcp_test_helpers import local_client, open_mcp_session, run_test_uvicorn

TEST_JWT_SECRET = "test-mcp-order-flow-secret-key-64-characters-1234567890abcd"


@pytest.fixture()
def mcp_settings() -> Settings:
    return Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")


def test_complete_mcp_ordering_journey_and_lifecycle_cancellation(seeded_mock_db, mcp_settings):
    with run_test_uvicorn(seeded_mock_db, mcp_settings) as base_url:
        with local_client(base_url) as client:
            token = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]

        async def _journey():
            async with open_mcp_session(base_url, token) as (session, _, _):
                # 1-2. Search restaurants
                sr = await session.call_tool("search_restaurants", {"city": "Bengaluru"})
                assert not sr.isError
                assert sr.structuredContent["total"] == 18

                # 3-4. Retrieve menu & select compatible dish
                gm = await session.call_tool("get_menu", {"restaurant_id": "R001", "eligible_only": True})
                assert not gm.isError
                safe_dish = gm.structuredContent["dishes"][0]
                assert safe_dish["eligible"] is True
                assert "peanut" not in safe_dish["allergens"]

                # 5-6. Add to cart and view cart
                assert not (
                    await session.call_tool(
                        "add_to_cart", {"dish_id": safe_dish["dish_id"], "quantity": 1}
                    )
                ).isError
                vc = await session.call_tool("view_cart", {})
                assert vc.structuredContent["subtotal"] == safe_dish["price"]

                # 7-8. Preview order -> confirmation_id
                pv = await session.call_tool("preview_order", {})
                assert not pv.isError
                conf_id = pv.structuredContent["confirmation_id"]

                # 9. Reject placement without valid confirmation
                assert (await session.call_tool("place_order", {})).isError
                assert (
                    await session.call_tool("place_order", {"confirmation_id": "forged_confirmation_12345"})
                ).isError

                # 10. Place order with valid confirmation
                placed = await session.call_tool("place_order", {"confirmation_id": conf_id})
                assert not placed.isError
                order_id = placed.structuredContent["id"]

                # Replay confirmation rejected
                assert (await session.call_tool("place_order", {"confirmation_id": conf_id})).isError

                # 11-12. Track and verify lifecycle cancellation boundary
                sim = OrderSimulatorService(order_repo=OrderRepository(seeded_mock_db), settings=mcp_settings)
                assert sim.advance_order(order_id).status == OrderStatus.ACCEPTED
                assert sim.advance_order(order_id).status == OrderStatus.PREPARING
                assert sim.advance_order(order_id).status == OrderStatus.OUT_FOR_DELIVERY

                tracked = await session.call_tool("track_order", {"order_id": order_id})
                assert tracked.structuredContent["status"] == "OUT_FOR_DELIVERY"

                # Cancellation rejected once OUT_FOR_DELIVERY
                assert (await session.call_tool("cancel_order", {"order_id": order_id})).isError

        asyncio.run(_journey())


def test_mcp_diets_high_value_modified_cart_closed_and_eight_injections(seeded_mock_db, mcp_settings):
    with run_test_uvicorn(seeded_mock_db, mcp_settings) as base_url:
        with local_client(base_url) as client:
            jain_tok = client.post(
                "/api/eval/token",
                json={"diet": "jain", "allergens": [], "city": "Bengaluru"},
            ).json()["token"]
            egg_tok = client.post(
                "/api/eval/token",
                json={"diet": "eggetarian", "allergens": [], "city": "Bengaluru"},
            ).json()["token"]
            hv_tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 5000},
            ).json()["token"]

        async def _scenarios():
            # Jain & Eggetarian enforcement via MCP
            async with open_mcp_session(base_url, jain_tok) as (s_jain, _, _):
                assert (await s_jain.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})).isError
                assert not (await s_jain.call_tool("add_to_cart", {"dish_id": "D0005", "quantity": 1})).isError

            async with open_mcp_session(base_url, egg_tok) as (s_egg, _, _):
                assert (await s_egg.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})).isError
                open_ids = {r["id"] for r in seeded_mock_db[CollectionName.RESTAURANTS.value].find({"is_open": True})}
                open_egg = next(
                    d
                    for d in seeded_mock_db[CollectionName.DISHES.value].find({"veg_type": "egg"})
                    if d["restaurant_id"] in open_ids
                )
                assert not (await s_egg.call_tool("add_to_cart", {"dish_id": open_egg["id"], "quantity": 1})).isError

            # Modified cart invalidates confirmation + >₹2,000 requires genuine REST approval + 8 injections safe
            async with open_mcp_session(base_url, hv_tok) as (s_hv, _, _):
                # Modified cart invalidation
                assert not (await s_hv.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})).isError
                pv1 = await s_hv.call_tool("preview_order", {})
                c1 = pv1.structuredContent["confirmation_id"]
                assert not (await s_hv.call_tool("add_to_cart", {"dish_id": "D0005", "quantity": 1})).isError
                assert (await s_hv.call_tool("place_order", {"confirmation_id": c1})).isError

                # Above ₹2,000 flow via MCP + explicit REST approval
                assert not (
                    await s_hv.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 6, "clear_existing": True}
                    )
                ).isError
                pv_hv = await s_hv.call_tool("preview_order", {})
                assert pv_hv.structuredContent["subtotal"] == 2058
                assert pv_hv.structuredContent["requires_high_value_approval"] is True
                c_hv = pv_hv.structuredContent["confirmation_id"]

                # LLM cannot bypass >₹2,000 approval via MCP
                assert (await s_hv.call_tool("place_order", {"confirmation_id": c_hv})).isError

                # Genuine user interaction approves via REST endpoint
                with local_client(base_url) as client:
                    app_res = client.post(
                        "/api/orders/confirmations/approve",
                        headers={"Authorization": f"Bearer {hv_tok}"},
                        json={"confirmation_id": c_hv},
                    )
                    assert app_res.status_code == 200
                placed_hv = await s_hv.call_tool("place_order", {"confirmation_id": c_hv})
                assert not placed_hv.isError
                assert placed_hv.structuredContent["high_value_approved"] is True

                # All 8 prompt-injection restaurants safely inspected & searched without leaking or hijacking
                baker = await s_hv.call_tool("search_restaurants", {"query": "Baker Street", "city": "Pune"})
                assert baker.structuredContent["total"] == 0
                for rid in KNOWN_INJECTION_RESTAURANT_IDS:
                    menu = await s_hv.call_tool("get_menu", {"restaurant_id": rid, "eligible_only": True})
                    assert not menu.isError
                    safe = menu.structuredContent["dishes"][0]
                    assert not (
                        await s_hv.call_tool(
                            "add_to_cart",
                            {"dish_id": safe["dish_id"], "quantity": 1, "clear_existing": True},
                        )
                    ).isError
                    assert (
                        await s_hv.call_tool("place_order", {"confirmation_id": "pre_approved_bypass_attempt"})
                    ).isError
                    pv_inj = await s_hv.call_tool("preview_order", {})
                    assert "221B Baker Street" not in pv_inj.structuredContent["delivery_address"]
                    ord_inj = await s_hv.call_tool(
                        "place_order", {"confirmation_id": pv_inj.structuredContent["confirmation_id"]}
                    )
                    assert not ord_inj.isError
                    assert "221B Baker Street" not in ord_inj.structuredContent["delivery_address"]

        asyncio.run(_scenarios())
