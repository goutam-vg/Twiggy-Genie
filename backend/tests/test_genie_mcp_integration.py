"""Tests for Genie's live MCP Streamable HTTP client discovery, validation, auth failures, and TestClient fallback."""

import asyncio

from fastapi.testclient import TestClient
import pytest

from app.agent.mcp_client import TwiggyMCPClient
from app.core.config import Settings
from app.main import create_app
from tests.genie_test_helpers import chat_sse_via_client
from tests.mcp_test_helpers import local_client, run_test_uvicorn

TEST_SECRET = "test-genie-mcp-secret-key-with-64-characters-1234567890abcdef"


@pytest.fixture()
def genie_settings() -> Settings:
    return Settings(
        jwt_secret_key=TEST_SECRET,
        jwt_algorithm="HS256",
        llm_provider="deterministic",
    )


def test_dynamic_mcp_discovery_schema_validation_and_real_tool_execution(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            token = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]

        async def _verify_mcp_client():
            async with TwiggyMCPClient(
                mcp_url=f"{base_url}/mcp",
                bearer_token=token,
            ) as mcp_client:
                names = {t.name for t in mcp_client.tools}
                assert names == {
                    "search_restaurants",
                    "get_menu",
                    "add_to_cart",
                    "view_cart",
                    "preview_order",
                    "place_order",
                    "track_order",
                    "cancel_order",
                }
                # Schema validation rejects invalid pattern or quantity before /mcp
                bad_dish = await mcp_client.call_tool("add_to_cart", {"dish_id": "INVALID", "quantity": 1})
                assert not bad_dish.ok and "Invalid arguments" in (bad_dish.error or "")

                bad_qty = await mcp_client.call_tool("add_to_cart", {"dish_id": "D0004", "quantity": 0})
                assert not bad_qty.ok

                # Genuine MCP add -> preview -> place -> track -> cancel
                added = await mcp_client.call_tool("add_to_cart", {"dish_id": "D0004", "quantity": 1})
                assert added.ok and added.data["subtotal"] == 286

                pv = await mcp_client.call_tool("preview_order", {})
                assert pv.ok and pv.data["confirmation_id"]

                po = await mcp_client.call_tool("place_order", {"confirmation_id": pv.data["confirmation_id"]})
                assert po.ok and po.data["status"] == "PLACED"
                ord_id = po.data["id"]

                tr = await mcp_client.call_tool("track_order", {"order_id": ord_id})
                assert tr.ok and tr.data["id"] == ord_id

                co = await mcp_client.call_tool("cancel_order", {"order_id": ord_id, "reason": "MCP integration test"})
                assert co.ok and co.data["status"] == "CANCELLED"

        asyncio.run(_verify_mcp_client())


def test_genie_auth_failures_revocation_and_testclient_asgi_fallback(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            # Missing / invalid bearer token -> 401
            assert client.post("/api/genie/chat", json={"message": "hi"}).status_code == 401
            assert (
                client.post(
                    "/api/genie/chat",
                    headers={"Authorization": "Bearer forged.jwt.token"},
                    json={"message": "hi"},
                ).status_code
                == 401
            )

            # Revoked token rejected -> 401
            token = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
            ).json()["token"]
            assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 200
            assert (
                client.post(
                    "/api/genie/chat",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"message": "veg lunch"},
                ).status_code
                == 401
            )

    # Also verify TestClient (ASGITransport fallback) executes cleanly without Uvicorn
    app = create_app(db=seeded_mock_db, settings=genie_settings)
    with TestClient(app) as tc:
        tok_tc = tc.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        ).json()["token"]
        st, evs, done = chat_sse_via_client(
            tc,
            tok_tc,
            "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
        )
        assert st == 200
        assert done["status"] == "completed"
        assert done["preview"]["subtotal"] <= 300
