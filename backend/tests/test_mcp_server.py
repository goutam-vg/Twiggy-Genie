"""Tests for MCP Streamable HTTP server startup, tool discovery, schemas, and transport security."""

import asyncio

import pytest

from app.core.config import Settings
from tests.mcp_test_helpers import local_client, open_mcp_session, run_test_uvicorn

TEST_JWT_SECRET = "test-mcp-server-secret-key-with-64-characters-1234567890abcdef"

EXPECTED_TOOL_NAMES = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@pytest.fixture()
def mcp_settings() -> Settings:
    return Settings(
        jwt_secret_key=TEST_JWT_SECRET,
        jwt_algorithm="HS256",
        cors_origins="http://localhost:5173,http://localhost:6274,http://127.0.0.1:6274",
    )


def test_mcp_server_initialization_tool_discovery_and_transport_security(seeded_mock_db, mcp_settings):
    with run_test_uvicorn(seeded_mock_db, mcp_settings) as base_url:
        with local_client(base_url) as client:
            # REST routes and /health continue working alongside /mcp
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            eval_res = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            )
            assert eval_res.status_code == 200
            token = eval_res.json()["token"]

            # DNS rebinding & Origin protection checks
            evil_origin = client.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Origin": "https://evil.attacker.example",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            )
            assert evil_origin.status_code == 403

            evil_host = client.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Host": "evil.attacker.example",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            )
            assert evil_host.status_code == 421

            # Production Render host and port patterns succeed while DNS rebinding protection stays active
            for allowed_host in (
                "twiggy-genie-backend-m955.onrender.com",
                "twiggy-genie-backend-m955.onrender.com:443",
            ):
                render_host_init = client.post(
                    "/mcp",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream",
                        "Host": allowed_host,
                    },
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2025-03-26",
                            "capabilities": {},
                            "clientInfo": {"name": "render-host-check", "version": "1.0.0"},
                        },
                    },
                )
                assert render_host_init.status_code == 200

            for dev_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
                dev_origin_init = client.post(
                    "/mcp",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream",
                        "Origin": dev_origin,
                    },
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2025-03-26",
                            "capabilities": {},
                            "clientInfo": {"name": "dev-origin-check", "version": "1.0.0"},
                        },
                    },
                )
                assert dev_origin_init.status_code == 200

            # Valid MCP Inspector browser Origin passes CORS preflight + exposes Mcp-Session-Id on POST
            cors_preflight = client.options(
                "/mcp",
                headers={
                    "Origin": "http://localhost:6274",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type,mcp-session-id",
                },
            )
            assert cors_preflight.status_code == 200
            assert cors_preflight.headers.get("access-control-allow-origin") == "http://localhost:6274"
            assert "authorization" in cors_preflight.headers.get("access-control-allow-headers", "").lower()

            cors_init = client.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                    "Origin": "http://localhost:6274",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "cors-check", "version": "1.0.0"},
                    },
                },
            )
            assert cors_init.status_code == 200
            assert cors_init.headers.get("access-control-allow-origin") == "http://localhost:6274"
            assert "mcp-session-id" in cors_init.headers.get("access-control-expose-headers", "").lower()

        async def _check_mcp():
            async with open_mcp_session(base_url, token) as (session, init_result, get_session_id):
                assert init_result.serverInfo.name == "Twiggy Genie MCP Server"
                assert get_session_id() is not None

                listed = await session.list_tools()
                tools_by_name = {t.name: t for t in listed.tools}
                assert set(tools_by_name.keys()) == EXPECTED_TOOL_NAMES

                for name, tool in tools_by_name.items():
                    assert tool.description and len(tool.description) > 15
                    assert isinstance(tool.inputSchema, dict)
                    assert tool.outputSchema is not None and isinstance(tool.outputSchema, dict)
                    assert tool.annotations is not None

                # Verify read-only vs modifying vs destructive annotations
                for ro_name in ("search_restaurants", "get_menu", "view_cart", "track_order"):
                    assert tools_by_name[ro_name].annotations.readOnlyHint is True
                    assert tools_by_name[ro_name].annotations.destructiveHint is False

                assert tools_by_name["add_to_cart"].annotations.readOnlyHint is False
                assert tools_by_name["add_to_cart"].annotations.destructiveHint is False
                assert tools_by_name["preview_order"].annotations.readOnlyHint is False
                assert tools_by_name["preview_order"].annotations.destructiveHint is False

                for dest_name in ("place_order", "cancel_order"):
                    assert tools_by_name[dest_name].annotations.readOnlyHint is False
                    assert tools_by_name[dest_name].annotations.destructiveHint is True

        asyncio.run(_check_mcp())
