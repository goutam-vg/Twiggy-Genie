"""Tests for Genie Server-Sent Events contract, redaction, concurrency, and client disconnection."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.agent.llm_provider import DeterministicTestProvider
from app.agent.orchestrator import GenieOrchestrator
from app.core.config import Settings
from app.database import CollectionName
from app.repositories import UserRepository
from tests.genie_test_helpers import chat_sse_via_client, parse_sse_events
from tests.mcp_test_helpers import local_client, run_test_uvicorn

TEST_SECRET = "test-genie-stream-secret-key-with-64-characters-1234567890abcd"


@pytest.fixture()
def genie_settings() -> Settings:
    return Settings(
        jwt_secret_key=TEST_SECRET,
        jwt_algorithm="HS256",
        llm_provider="deterministic",
    )


def test_sse_events_streaming_redaction_and_full_trace(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]

            st1, evs1, d1 = chat_sse_via_client(
                client,
                tok,
                "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            )
            assert st1 == 200
            names1 = [e["event"] for e in evs1]
            assert names1[0] == "message_start"
            assert "tool_call_started" in names1
            assert "tool_call_completed" in names1
            assert "cart_updated" in names1
            assert "order_preview_created" in names1
            assert "confirmation_required" in names1
            assert "message_delta" in names1
            assert names1[-1] == "message_completed"

            # Turn 2: confirm -> order_placed SSE event; confirmation_id must be redacted in traces
            st2, evs2, d2 = chat_sse_via_client(
                client, tok, "Yes, place the order.", conversation_id=d1["conversation_id"]
            )
            assert st2 == 200
            names2 = [e["event"] for e in evs2]
            assert "order_placed" in names2
            po_trace = next(t for t in d2["tool_traces"] if t["tool_name"] == "place_order")
            assert po_trace["arguments"]["confirmation_id"] == "<redacted>"
            assert tok not in str(evs2)


def test_concurrent_multi_user_streaming_isolated(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            toks = [
                client.post(
                    "/api/eval/token",
                    json={"diet": "veg", "allergens": ["peanut"], "city": city, "budget": 500},
                ).json()["token"]
                for city in ("Bengaluru", "Mumbai", "Delhi")
            ]

        prompts = [
            "order something spicy under 300, no peanuts, I am vegetarian",
            "order a south indian dish under 350",
            "jain food",
        ]

        def _worker(idx: int):
            with local_client(base_url) as cli:
                st, evs, done = chat_sse_via_client(cli, toks[idx], prompts[idx])
                return idx, st, done

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(_worker, [0, 1, 2]))

        for idx, st, done in results:
            assert st == 200
            expected_city = ("Bengaluru", "Mumbai", "Delhi")[idx]
            assert done["preview"]["city"] == expected_city


def test_client_disconnection_aborts_without_placing_order(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]
            uid = client.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).json()["id"]

            _, _, d1 = chat_sse_via_client(
                client, tok, "order rava upma in Bengaluru"
            )
            conv_id = d1["conversation_id"]

        user = UserRepository(seeded_mock_db).get_by_id(uid)
        orchestrator = GenieOrchestrator(
            db=seeded_mock_db,
            settings=genie_settings,
            llm_provider=DeterministicTestProvider(),
            mcp_url=f"{base_url}/mcp",
            api_base_url=base_url,
        )
        conv = orchestrator.resolve_conversation(user=user, conversation_id=conv_id, initial_title="disc")

        async def _always_disconnected() -> bool:
            return True

        async def _run_disconnected():
            frames = []
            async for frame in orchestrator.stream_chat(
                user=user,
                bearer_token=tok,
                conversation=conv,
                message="Yes, place the order.",
                is_disconnected_fn=_always_disconnected,
            ):
                frames.append(frame)
            return frames

        frames = asyncio.run(_run_disconnected())
        events = parse_sse_events("".join(frames))
        assert not any(e["event"] == "order_placed" for e in events)
        assert seeded_mock_db[CollectionName.ORDERS.value].count_documents({"user_id": uid}) == 0
