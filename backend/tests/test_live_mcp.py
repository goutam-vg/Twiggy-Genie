"""Live MongoDB Atlas end-to-end MCP Streamable HTTP integration tests."""

import asyncio

import pytest

from app.core.config import get_settings
from app.database import CollectionName
from tests.mcp_test_helpers import local_client, open_mcp_session, run_test_uvicorn


@pytest.mark.live_db
def test_live_atlas_mcp_complete_journey_security_and_isolation(live_db_manager):
    """Test real Streamable HTTP MCP endpoint end-to-end against live MongoDB Atlas."""
    settings = get_settings()
    if not settings.has_jwt_secret():
        pytest.skip("JWT_SECRET_KEY is not configured in .env.")

    db = live_db_manager.get_database()
    user_ids = []
    order_ids = []

    try:
        with run_test_uvicorn(db, settings) as base_url:
            with local_client(base_url) as client:
                tok_a = client.post(
                    "/api/eval/token",
                    json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 5000},
                ).json()["token"]
                tok_b = client.post(
                    "/api/eval/token",
                    json={"diet": "jain", "allergens": [], "city": "Mumbai", "budget": 500},
                ).json()["token"]

                uid_a = client.get(
                    "/api/me", headers={"Authorization": f"Bearer {tok_a}"}
                ).json()["id"]
                uid_b = client.get(
                    "/api/me", headers={"Authorization": f"Bearer {tok_b}"}
                ).json()["id"]
                user_ids.extend([uid_a, uid_b])

            async def _live_flow():
                async with open_mcp_session(base_url, tok_a) as (sess_a, _, _):
                    async with open_mcp_session(base_url, tok_b) as (sess_b, _, _):
                        listed = await sess_a.list_tools()
                        assert len(listed.tools) == 8

                        # Search & menu on live Atlas
                        sr = await sess_a.call_tool("search_restaurants", {"max_eta_minutes": 40})
                        assert not sr.isError
                        assert sr.structuredContent["total"] > 0

                        # Closed restaurant rejection (R013)
                        r013_dish = db[CollectionName.DISHES.value].find_one({"restaurant_id": "R013"})
                        assert (await sess_a.call_tool("add_to_cart", {"dish_id": r013_dish["id"], "quantity": 1})).isError

                        # Peanut dish rejected (D0010), safe D0004 added
                        assert (await sess_a.call_tool("add_to_cart", {"dish_id": "D0010", "quantity": 1})).isError
                        assert not (await sess_a.call_tool("add_to_cart", {"dish_id": "D0004", "quantity": 1})).isError

                        pv = await sess_a.call_tool("preview_order", {})
                        conf_id = pv.structuredContent["confirmation_id"]
                        placed = await sess_a.call_tool("place_order", {"confirmation_id": conf_id})
                        assert not placed.isError
                        ord_id = placed.structuredContent["id"]
                        order_ids.append(ord_id)

                        # Cross-user isolation on live Atlas
                        assert (await sess_b.call_tool("track_order", {"order_id": ord_id})).isError
                        assert (await sess_b.call_tool("cancel_order", {"order_id": ord_id})).isError

                        # Cancel own order
                        cancelled = await sess_a.call_tool("cancel_order", {"order_id": ord_id})
                        assert not cancelled.isError
                        assert cancelled.structuredContent["status"] == "CANCELLED"

            asyncio.run(_live_flow())
    finally:
        if order_ids:
            db[CollectionName.ORDERS.value].delete_many({"id": {"$in": order_ids}})
        if user_ids:
            db[CollectionName.ORDER_CONFIRMATIONS.value].delete_many(
                {"user_id": {"$in": user_ids}}
            )
            db[CollectionName.CARTS.value].delete_many({"user_id": {"$in": user_ids}})
            db[CollectionName.TOKEN_REVOCATIONS.value].delete_many(
                {"user_id": {"$in": user_ids}}
            )
            db[CollectionName.USERS.value].delete_many({"id": {"$in": user_ids}})
