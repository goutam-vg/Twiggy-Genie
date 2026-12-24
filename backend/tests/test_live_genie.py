"""Live MongoDB Atlas end-to-end Genie integration tests and optional live Gemini/Groq smoke test."""

import os
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from app.core.config import get_settings
from app.database import CollectionName
from app.main import create_app
from tests.genie_test_helpers import chat_sse_via_client
from tests.mcp_test_helpers import local_client


def _cleanup_user_data(db, user_ids, order_ids, conv_ids):
    if order_ids:
        db[CollectionName.ORDERS.value].delete_many({"id": {"$in": order_ids}})
    if conv_ids:
        db[CollectionName.CONVERSATIONS.value].delete_many({"id": {"$in": conv_ids}})
    if user_ids:
        db[CollectionName.ORDER_CONFIRMATIONS.value].delete_many({"user_id": {"$in": user_ids}})
        db[CollectionName.CARTS.value].delete_many({"user_id": {"$in": user_ids}})
        db[CollectionName.TOKEN_REVOCATIONS.value].delete_many({"user_id": {"$in": user_ids}})
        db[CollectionName.USERS.value].delete_many({"id": {"$in": user_ids}})


@pytest.mark.live_db
def test_live_atlas_genie_end_to_end_deterministic_journey(live_db_manager):
    """Run multi-turn Genie ordering, confirmation, tracking, and cleanup against live MongoDB Atlas."""
    settings = get_settings()
    if not settings.has_jwt_secret():
        pytest.skip("JWT_SECRET_KEY is not configured in .env.")

    db = live_db_manager.get_database()
    det_settings = settings.model_copy(update={"llm_provider": "deterministic"})

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    det_settings = det_settings.model_copy(
        update={
            "mcp_issuer_url": f"http://127.0.0.1:{port}",
            "mcp_resource_server_url": f"http://127.0.0.1:{port}/mcp",
        }
    )
    app = create_app(db=db, settings=det_settings)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()

    user_ids = []
    order_ids = []
    conv_ids = []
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
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
            ).json()["token"]
            uid = cli.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).json()["id"]
            user_ids.append(uid)

            st1, _, d1 = chat_sse_via_client(
                cli,
                tok,
                "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            )
            assert st1 == 200
            conv_id = d1["conversation_id"]
            conv_ids.append(conv_id)
            assert d1["preview"]["subtotal"] <= 300
            assert d1["order"] is None

            st2, _, d2 = chat_sse_via_client(
                cli, tok, "Yes, place the order.", conversation_id=conv_id
            )
            assert st2 == 200
            assert d2["order"] is not None
            order_ids.append(d2["order"]["id"])

            st3, _, d3 = chat_sse_via_client(cli, tok, "Track my order.", conversation_id=conv_id)
            assert st3 == 200 and d3["order"]["id"] == d2["order"]["id"]

            st4, _, d4 = chat_sse_via_client(cli, tok, "Cancel my order.", conversation_id=conv_id)
            assert st4 == 200 and d4["order"]["status"] == "CANCELLED"
    finally:
        server.should_exit = True
        th.join(timeout=5)
        _cleanup_user_data(db, user_ids, order_ids, conv_ids)


@pytest.mark.live_llm
def test_live_llm_provider_smoke_opt_in(live_db_manager):
    """Opt-in live LLM smoke test (runs only when `-m live_llm` is explicitly invoked)."""
    if os.getenv("RUN_LIVE_LLM_SMOKE", "").lower() not in {"1", "true", "yes"}:
        pytest.skip("Set RUN_LIVE_LLM_SMOKE=1 and run `-m live_llm` to execute paid/external LLM calls.")

    settings = get_settings()
    if not settings.has_jwt_secret() or not settings.has_llm_api_key():
        pytest.skip("Live LLM provider key or JWT secret not configured.")

    db = live_db_manager.get_database()
    live_model = os.getenv("LIVE_LLM_MODEL") or (
        "gemini-3.1-flash-lite-preview"
        if settings.llm_provider == "gemini" and settings.llm_model == "gemini-2.5-flash"
        else settings.llm_model
    )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    scoped = settings.model_copy(
        update={
            "llm_model": live_model,
            "mcp_issuer_url": f"http://127.0.0.1:{port}",
            "mcp_resource_server_url": f"http://127.0.0.1:{port}/mcp",
        }
    )
    app = create_app(db=db, settings=scoped)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()

    user_ids = []
    conv_ids = []
    try:
        base_url = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base_url, trust_env=False, timeout=60.0) as cli:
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
            uid = cli.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).json()["id"]
            user_ids.append(uid)

            st, evs, done = chat_sse_via_client(
                cli,
                tok,
                "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            )
            assert st == 200
            if done.get("conversation_id"):
                conv_ids.append(done["conversation_id"])
            assert done["status"] == "completed"
            assert done["order"] is None
            assert len(done["tool_traces"]) >= 1
    finally:
        server.should_exit = True
        th.join(timeout=5)
        _cleanup_user_data(db, user_ids, [], conv_ids)
