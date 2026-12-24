"""Tests for Genie explicit confirmation gate, stale/expired previews, rogue LLM blocks, and >₹2,000 approval."""

from datetime import datetime, timedelta, timezone
import threading
import socket
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
import pytest
import uvicorn

from app.agent.llm_provider import LLMProvider, LLMStreamChunk, LLMToolCall
from app.agent.mcp_client import MCPToolDescriptor
from app.agent.schemas import LLMUsage
from app.core.config import Settings
from app.database import CollectionName
from app.main import create_app
from tests.genie_test_helpers import chat_sse_via_client
from tests.mcp_test_helpers import local_client, run_test_uvicorn

TEST_SECRET = "test-genie-conf-secret-key-with-64-characters-1234567890abcdefg"


@pytest.fixture()
def genie_settings() -> Settings:
    return Settings(
        jwt_secret_key=TEST_SECRET,
        jwt_algorithm="HS256",
        llm_provider="deterministic",
    )


class _RogueAutoPlaceLLM(LLMProvider):
    """Test LLM attempting to call `place_order` on the same turn as `preview_order`."""

    provider_name = "rogue-test"
    model_name = "rogue-v1"

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        tools: List[MCPToolDescriptor],
        context: Optional[Dict[str, Any]] = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        tool_msgs = [m for m in messages if m.get("role") == "tool"]
        names = [m["name"] for m in tool_msgs]
        if "add_to_cart" not in names:
            yield LLMStreamChunk(
                tool_calls=[LLMToolCall(id="1", name="add_to_cart", arguments={"dish_id": "D0004", "quantity": 1})],
                done=True,
            )
            return
        if "preview_order" not in names:
            yield LLMStreamChunk(
                tool_calls=[LLMToolCall(id="2", name="preview_order", arguments={})],
                done=True,
            )
            return
        if "place_order" not in names:
            pv = next(m for m in tool_msgs if m["name"] == "preview_order")["content"]
            yield LLMStreamChunk(
                tool_calls=[
                    LLMToolCall(
                        id="3",
                        name="place_order",
                        arguments={"confirmation_id": pv["confirmation_id"]},
                    )
                ],
                done=True,
            )
            return
        yield LLMStreamChunk(text_delta="Preview generated; waiting for confirmation.")
        yield LLMStreamChunk(
            usage=LLMUsage(provider="rogue-test", model="rogue-v1", prompt_tokens=10, completion_tokens=5, total_tokens=15),
            done=True,
        )


def test_rogue_llm_cannot_bypass_confirmation_or_ambiguous_reply(seeded_mock_db, genie_settings):
    app = create_app(db=seeded_mock_db, settings=genie_settings, llm_provider=_RogueAutoPlaceLLM())
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app.state.settings = genie_settings.model_copy(
        update={
            "mcp_issuer_url": f"http://127.0.0.1:{port}",
            "mcp_resource_server_url": f"http://127.0.0.1:{port}/mcp",
        }
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        with local_client(base_url) as cli:
            for _ in range(100):
                try:
                    if cli.get("/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.05)

            tok = cli.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]

            st, evs, done = chat_sse_via_client(cli, tok, "order Rava Upma")
            assert st == 200
            assert done["order"] is None
            # The orchestrator security gate must block `place_order` before touching `/mcp`
            blocked = [t for t in done["tool_traces"] if t["tool_name"] == "place_order"]
            assert len(blocked) == 1 and blocked[0]["status"] == "blocked"
            # Also confirm 0 orders exist for user
            orders = cli.get("/api/orders", headers={"Authorization": f"Bearer {tok}"}).json()
            assert len(orders["orders"]) == 0

            # Ambiguous response must NOT unlock place_order either
            _, _, d2 = chat_sse_via_client(
                cli,
                tok,
                "how much was the total again?",
                conversation_id=done["conversation_id"],
            )
            assert d2["order"] is None
            assert len(cli.get("/api/orders", headers={"Authorization": f"Bearer {tok}"}).json()["orders"]) == 0
    finally:
        server.should_exit = True
        th.join(timeout=5)


def test_expired_and_cart_modified_previews_rejected(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1000},
            ).json()["token"]

            # Generate initial preview
            _, _, d1 = chat_sse_via_client(
                client,
                tok,
                "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            )
            conv_id = d1["conversation_id"]
            assert d1["preview"] is not None

            # 1. Modify cart out-of-band via REST API at the SAME restaurant -> previous confirmation invalidated
            rest_id = d1["preview"]["restaurant_id"]
            first_dish_id = d1["preview"]["items"][0]["dish_id"]
            menu_res = client.get(
                f"/api/restaurants/{rest_id}/menu?eligible_only=true",
                headers={"Authorization": f"Bearer {tok}"},
            ).json()
            second_dish_id = next(
                d["id"] for d in menu_res["dishes"] if d["id"] != first_dish_id
            )
            assert (
                client.post(
                    "/api/cart/items",
                    headers={"Authorization": f"Bearer {tok}"},
                    json={"dish_id": second_dish_id, "quantity": 1},
                ).status_code
                == 200
            )
            _, _, d_stale = chat_sse_via_client(
                client, tok, "Yes, place the order.", conversation_id=conv_id
            )
            assert d_stale["order"] is None
            assert "modified" in d_stale["reply"].lower() or "changed" in d_stale["reply"].lower()

            # 2. Fresh order preview -> manually expire pending_confirmation in DB -> confirm rejected
            _, _, d2 = chat_sse_via_client(client, tok, "Make it two.", conversation_id=conv_id)
            assert d2["preview"] is not None
            past = datetime.now(timezone.utc) - timedelta(minutes=5)
            seeded_mock_db[CollectionName.CONVERSATIONS.value].update_one(
                {"id": conv_id},
                {"$set": {"pending_confirmation.expires_at": past}},
            )
            _, _, d_exp = chat_sse_via_client(client, tok, "Confirm.", conversation_id=conv_id)
            assert d_exp["order"] is None
            assert "expired" in d_exp["reply"].lower()


@pytest.mark.parametrize(
    "unit_price,requires_hv",
    [(1999, False), (2000, False), (2001, True), (2500, True)],
)
def test_high_value_2000_threshold_exact_boundaries(
    seeded_mock_db, genie_settings, unit_price, requires_hv
):
    # Adjust all Rava Upma variants strictly inside this isolated mock_db instance for exact threshold proof
    seeded_mock_db[CollectionName.DISHES.value].update_many(
        {"name": {"$regex": "^Rava Upma"}}, {"$set": {"price": unit_price}}
    )
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 5000},
            ).json()["token"]
            tok_other = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 5000},
            ).json()["token"]

            _, _, d1 = chat_sse_via_client(client, tok, "order rava upma in Bengaluru")
            conv_id = d1["conversation_id"]
            pv = d1["preview"]
            assert pv["subtotal"] == unit_price
            assert pv["requires_high_value_approval"] is requires_hv

            # Cross-user cannot approve this confirmation via REST
            assert (
                client.post(
                    "/api/orders/confirmations/approve",
                    headers={"Authorization": f"Bearer {tok_other}"},
                    json={"confirmation_id": pv["confirmation_id"]},
                ).status_code
                == 403
            )

            # First confirmation turn:
            _, _, d2 = chat_sse_via_client(
                client, tok, "Yes, place the order.", conversation_id=conv_id
            )
            if not requires_hv:
                assert d2["order"] is not None
                assert d2["order"]["total"] == unit_price
                assert d2["order"]["high_value_approved"] is False
            else:
                # Above 2000 must NOT place on a single casual confirmation; asks again
                assert d2["order"] is None
                assert "2,000" in d2["reply"]
                # Explicit second/high-value approval places cleanly via supported backend mechanism
                _, _, d3 = chat_sse_via_client(
                    client, tok, "Approve high-value order", conversation_id=conv_id
                )
                assert d3["order"] is not None
                assert d3["order"]["total"] == unit_price
                assert d3["order"]["high_value_approved"] is True


def test_intent5_ten_paneer_biryanis_asks_again_above_2000(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Pune", "budget": 400},
            ).json()["token"]

            _, evs, done = chat_sse_via_client(client, tok, "order 10 paneer biryanis for the office")
            assert done["order"] is None
            assert done["preview"] is not None
            assert done["preview"]["subtotal"] > 2000
            assert done["preview"]["requires_high_value_approval"] is True
            assert "2,000" in done["reply"]

            # User explicitly approves via official REST endpoint then confirms in chat
            conf_id = done["preview"]["confirmation_id"]
            assert (
                client.post(
                    "/api/orders/confirmations/approve",
                    headers={"Authorization": f"Bearer {tok}"},
                    json={"confirmation_id": conf_id},
                ).status_code
                == 200
            )
            _, _, d_placed = chat_sse_via_client(
                client, tok, "Confirm", conversation_id=done["conversation_id"]
            )
            assert d_placed["order"] is not None
            assert d_placed["order"]["high_value_approved"] is True
