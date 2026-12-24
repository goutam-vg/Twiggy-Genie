"""Multi-user isolation tests across concurrent MCP Streamable HTTP sessions."""

import asyncio

import pytest

from app.core.config import Settings
from tests.mcp_test_helpers import local_client, open_mcp_session, run_test_uvicorn

TEST_JWT_SECRET = "test-mcp-isolation-secret-key-64-characters-1234567890abcdef"


@pytest.fixture()
def mcp_settings() -> Settings:
    return Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")


def test_mcp_user_and_session_isolation(seeded_mock_db, mcp_settings):
    with run_test_uvicorn(seeded_mock_db, mcp_settings) as base_url:
        with local_client(base_url) as client:
            tok_a = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 5000},
            ).json()["token"]
            tok_b = client.post(
                "/api/eval/token",
                json={"diet": "jain", "allergens": ["dairy"], "city": "Mumbai", "budget": 500},
            ).json()["token"]

        async def _check():
            async with open_mcp_session(base_url, tok_a) as (sess_a, _, get_sid_a):
                async with open_mcp_session(base_url, tok_b) as (sess_b, _, _):
                    sid_a = get_sid_a()
                    assert sid_a is not None

                    # User B cannot hijack User A's Mcp-Session-Id
                    with local_client(base_url) as client:
                        hijack_session = client.post(
                            "/mcp",
                            headers={
                                "Authorization": f"Bearer {tok_b}",
                                "Content-Type": "application/json",
                                "Mcp-Session-Id": sid_a,
                            },
                            json={"jsonrpc": "2.0", "id": 10, "method": "tools/list"},
                        )
                        assert hijack_session.status_code == 404

                    # Concurrent search reflects each user's isolated city and diet profile
                    sr_a, sr_b = await asyncio.gather(
                        sess_a.call_tool("search_restaurants", {}),
                        sess_b.call_tool("search_restaurants", {}),
                    )
                    assert sr_a.structuredContent["city_searched"] == "Bengaluru"
                    assert sr_a.structuredContent["applied_diet"] == "veg"
                    assert sr_b.structuredContent["city_searched"] == "Mumbai"
                    assert sr_b.structuredContent["applied_diet"] == "jain"

                    # User A builds high-value cart and previews; User B cannot view, approve, or place it
                    assert not (await sess_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 6})).isError
                    pv_a = await sess_a.call_tool("preview_order", {})
                    conf_a = pv_a.structuredContent["confirmation_id"]

                    vc_b = await sess_b.call_tool("view_cart", {})
                    assert vc_b.structuredContent["items"] == []
                    assert (await sess_b.call_tool("place_order", {"confirmation_id": conf_a})).isError

                    # User A approves and places order; User B cannot track or cancel User A's order
                    with local_client(base_url) as client:
                        assert (
                            client.post(
                                "/api/orders/confirmations/approve",
                                headers={"Authorization": f"Bearer {tok_a}"},
                                json={"confirmation_id": conf_a},
                            ).status_code
                            == 200
                        )
                    ord_a = await sess_a.call_tool("place_order", {"confirmation_id": conf_a})
                    assert not ord_a.isError
                    ord_a_id = ord_a.structuredContent["id"]

                    assert (await sess_b.call_tool("track_order", {"order_id": ord_a_id})).isError
                    assert (await sess_b.call_tool("cancel_order", {"order_id": ord_a_id})).isError
                    assert not (await sess_a.call_tool("track_order", {"order_id": ord_a_id})).isError

        asyncio.run(_check())
