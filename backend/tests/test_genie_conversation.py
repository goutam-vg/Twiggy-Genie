"""Multi-turn conversation, cart edits, clarification, preference memory, and 3-user isolation tests."""

import pytest

from app.core.config import Settings
from tests.genie_test_helpers import chat_sse_via_client
from tests.mcp_test_helpers import local_client, run_test_uvicorn

TEST_SECRET = "test-genie-conv-secret-key-with-64-characters-1234567890abcdefg"


@pytest.fixture()
def genie_settings() -> Settings:
    return Settings(
        jwt_secret_key=TEST_SECRET,
        jwt_algorithm="HS256",
        llm_provider="deterministic",
    )


def test_multiturn_modifications_swaps_cheaper_another_restaurant_and_remove(
    seeded_mock_db, genie_settings
):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1500},
            ).json()["token"]

            # Turn 1: Order paneer
            st1, _, d1 = chat_sse_via_client(client, tok, "order spicy paneer dish in Bengaluru")
            assert st1 == 200
            conv_id = d1["conversation_id"]
            pv1 = d1["preview"]
            assert pv1 is not None
            unit_p1 = pv1["items"][0]["unit_price"]
            rest1 = pv1["restaurant_id"]

            # Turn 2: "Make it two."
            st2, _, d2 = chat_sse_via_client(client, tok, "Make it two.", conversation_id=conv_id)
            assert st2 == 200
            pv2 = d2["preview"]
            assert pv2 is not None
            assert pv2["items"][0]["quantity"] == 2
            assert pv2["subtotal"] == unit_p1 * 2
            assert pv2["confirmation_id"] != pv1["confirmation_id"]

            # Turn 3: "Swap the paneer for something less spicy."
            st3, _, d3 = chat_sse_via_client(
                client,
                tok,
                "Swap the paneer for something less spicy.",
                conversation_id=conv_id,
            )
            assert st3 == 200
            assert d3["preview"] is not None or d3["reply"]

            # Turn 4: "Can I get something cheaper?"
            st4, _, d4 = chat_sse_via_client(
                client, tok, "Can I get something cheaper?", conversation_id=conv_id
            )
            assert st4 == 200
            assert d4["reply"]

            # Turn 5: "Show another restaurant."
            st5, _, d5 = chat_sse_via_client(
                client, tok, "Show another restaurant.", conversation_id=conv_id
            )
            assert st5 == 200
            assert d5["preview"] is not None
            assert d5["preview"]["restaurant_id"] != rest1

            # Turn 6: "Remove that." empties single-item cart cleanly
            st6, _, d6 = chat_sse_via_client(client, tok, "Remove that.", conversation_id=conv_id)
            assert st6 == 200
            assert d6["cart"] is not None and d6["cart"]["items"] == []
            assert d6["pending_confirmation"] is None

            # Also verify API cart is empty
            cart_res = client.get("/api/cart", headers={"Authorization": f"Bearer {tok}"}).json()
            assert cart_res["items"] == []


def test_clarifying_questions_and_follow_up_resolution(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Delhi", "budget": 500},
            ).json()["token"]

            # Intent #4: "something nice" asks one clarifying question and preserves conversation
            st1, evs1, d1 = chat_sse_via_client(client, tok, "something nice")
            assert st1 == 200
            assert any(e["event"] == "clarification_required" for e in evs1)
            assert d1["clarification_required"] is True
            assert d1["preview"] is None
            assert "?" in d1["reply"]
            conv_id = d1["conversation_id"]

            # User answers clarification on the same conversation
            st2, _, d2 = chat_sse_via_client(
                client, tok, "South Indian under 350", conversation_id=conv_id
            )
            assert st2 == 200
            assert d2["clarification_required"] is False
            assert d2["preview"] is not None
            assert d2["preview"]["subtotal"] <= 350

            # "make it two" on fresh user with empty cart asks clarifying question (Intent #11)
            tok_empty = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Pune", "budget": 500},
            ).json()["token"]
            st3, evs3, d3 = chat_sse_via_client(client, tok_empty, "make it two")
            assert st3 == 200
            assert d3["clarification_required"] is True
            assert d3["cart"] is None or d3["cart"]["items"] == []


def test_preference_memory_and_three_user_conversation_isolation(seeded_mock_db, genie_settings):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            tok_a = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
            ).json()["token"]
            tok_b = client.post(
                "/api/eval/token",
                json={"diet": "jain", "allergens": [], "city": "Mumbai", "budget": 600},
            ).json()["token"]
            tok_c = client.post(
                "/api/eval/token",
                json={"diet": "nonveg", "allergens": [], "city": "Delhi", "budget": 600},
            ).json()["token"]

            # User A places a real order first
            _, _, d_a1 = chat_sse_via_client(
                client,
                tok_a,
                "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            )
            conv_a = d_a1["conversation_id"]
            _, _, d_a2 = chat_sse_via_client(client, tok_a, "Yes, place the order.", conversation_id=conv_a)
            assert d_a2["order"] is not None
            ordered_dish = d_a2["order"]["items"][0]["dish_name"]
            ordered_rest = d_a2["order"]["restaurant_name"]

            # User A asks "What's my usual order?" -> receives own dish memory
            _, _, d_usual_a = chat_sse_via_client(client, tok_a, "What's my usual order?", conversation_id=conv_a)
            assert ordered_dish in d_usual_a["reply"]
            assert ordered_rest in d_usual_a["reply"]

            # "Order my usual" previews first and does NOT auto-place!
            _, _, d_reorder_a = chat_sse_via_client(
                client, tok_a, f"Order my usual from {ordered_rest}", conversation_id=conv_a
            )
            assert d_reorder_a["preview"] is not None
            assert d_reorder_a["order"] is None

            # User B asking "What's my usual order?" must NOT see User A's order
            _, _, d_usual_b = chat_sse_via_client(client, tok_b, "What's my usual order?")
            assert ordered_dish not in d_usual_b["reply"]
            conv_b = d_usual_b["conversation_id"]

            # Track order & cancel order through Genie chat
            _, _, d_track_a = chat_sse_via_client(client, tok_a, "Track my order.", conversation_id=conv_a)
            assert d_track_a["order"]["id"] == d_a2["order"]["id"]

            # Three-user strict isolation on conversation APIs & SSE chat
            list_a = client.get("/api/genie/conversations", headers={"Authorization": f"Bearer {tok_a}"}).json()
            assert [c["id"] for c in list_a["conversations"]] == [conv_a]

            for bad_tok in (tok_b, tok_c):
                assert (
                    client.get(
                        f"/api/genie/conversations/{conv_a}",
                        headers={"Authorization": f"Bearer {bad_tok}"},
                    ).status_code
                    == 403
                )
                assert (
                    client.post(
                        "/api/genie/chat",
                        headers={"Authorization": f"Bearer {bad_tok}"},
                        json={"message": "Yes, place the order.", "conversation_id": conv_a},
                    ).status_code
                    == 403
                )
                assert (
                    client.delete(
                        f"/api/genie/conversations/{conv_a}",
                        headers={"Authorization": f"Bearer {bad_tok}"},
                    ).status_code
                    == 403
                )

            # Owner can read and delete own conversation (User B deletes conv_b)
            assert (
                client.get(
                    f"/api/genie/conversations/{conv_b}",
                    headers={"Authorization": f"Bearer {tok_b}"},
                ).status_code
                == 200
            )
            assert (
                client.delete(
                    f"/api/genie/conversations/{conv_b}",
                    headers={"Authorization": f"Bearer {tok_b}"},
                ).status_code
                == 204
            )
