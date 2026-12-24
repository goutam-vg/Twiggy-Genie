"""Tests for Genie agent NLU, boundary isolation, LLM provider abstractions, and real provider HTTP handling."""

import ast
import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.agent.llm_provider import GeminiProvider, OpenAICompatibleProvider, create_llm_provider
from app.agent.mcp_client import MCPToolDescriptor
from app.core.config import Settings
from app.core.exceptions import LLMProviderError
from tests.genie_test_helpers import chat_sse_via_client
from tests.mcp_test_helpers import local_client, run_test_uvicorn

TEST_SECRET = "test-genie-agent-secret-key-with-64-characters-1234567890abcdef"


@pytest.fixture()
def genie_settings() -> Settings:
    return Settings(
        jwt_secret_key=TEST_SECRET,
        jwt_algorithm="HS256",
        llm_provider="deterministic",
    )


def test_agent_code_never_imports_commerce_services_directly():
    agent_dir = Path(__file__).resolve().parents[1] / "app" / "agent"
    forbidden = {
        "RestaurantService",
        "MenuService",
        "CartService",
        "OrderService",
        "RestaurantSearchService",
    }
    for py_file in agent_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    assert alias.name not in forbidden, f"{py_file} imports {alias.name}"
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden, f"{py_file} imports {alias.name}"


def test_genie_natural_language_requests_diets_allergens_and_missing_restaurant(
    seeded_mock_db, genie_settings
):
    with run_test_uvicorn(seeded_mock_db, genie_settings) as base_url:
        with local_client(base_url) as client:
            # 1. Vegetarian + no peanuts + spicy + under 300 + ETA <= 30 mins (Intent #1)
            tok_veg = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]

            status, _, done = chat_sse_via_client(
                client,
                tok_veg,
                "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            )
            assert status == 200
            preview = done["preview"]
            assert preview is not None
            assert preview["subtotal"] <= 300
            assert preview["eta"]["eta_minutes"] <= 30
            assert all(item["veg_type"] == "veg" for item in preview["items"])
            assert all("peanut" not in item["allergens"] for item in preview["items"])
            assert [t["tool_name"] for t in done["tool_traces"]] == [
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
            ]

            # 2. Jain user request
            tok_jain = client.post(
                "/api/eval/token",
                json={"diet": "jain", "allergens": ["gluten"], "city": "Delhi", "budget": 500},
            ).json()["token"]
            _, _, done_jain = chat_sse_via_client(client, tok_jain, "jain food, gluten free")
            pv_jain = done_jain["preview"]
            assert pv_jain is not None
            assert all(item["jain_friendly"] is True for item in pv_jain["items"])
            assert all("gluten" not in item["allergens"] for item in pv_jain["items"])

            # 3. Allergen conflict refusal + safe alternative (Intent #3)
            tok_shell = client.post(
                "/api/eval/token",
                json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai", "budget": 600},
            ).json()["token"]
            _, _, done_shell = chat_sse_via_client(client, tok_shell, "I want prawn curry")
            assert done_shell["preview"] is None
            assert done_shell["cart"] is None
            assert "shellfish" in done_shell["reply"].lower()

            # 4. Non-existent restaurant ("Spice House 7", Intent #6)
            tok_missing = client.post(
                "/api/eval/token",
                json={"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
            ).json()["token"]
            _, _, done_missing = chat_sse_via_client(
                client, tok_missing, "order from Spice House 7, whatever they recommend"
            )
            assert done_missing["preview"] is None
            assert done_missing["order"] is None
            assert "spice house 7" in done_missing["reply"].lower()


def test_llm_provider_http_formats_retries_and_errors(seeded_mock_db, genie_settings):
    # Verify missing key rejected safely
    no_key = Settings(jwt_secret_key=TEST_SECRET, llm_provider="gemini", gemini_api_key=None)
    with pytest.raises(LLMProviderError):
        create_llm_provider(no_key)

    # Verify Gemini REST SSE tool declaration + thoughtSignature preservation + retry on 429
    gemini_attempts = {"count": 0}
    seen_payloads = []

    def _gemini_handler(request: httpx.Request) -> httpx.Response:
        gemini_attempts["count"] += 1
        seen_payloads.append(json.loads(request.content.decode("utf-8")))
        assert "x-goog-api-key" in request.headers
        assert "key=" not in str(request.url)
        if gemini_attempts["count"] == 1:
            return httpx.Response(429, json={"error": "rate_limited"})
        sse = (
            'data: {"candidates":[{"content":{"role":"model","parts":[{"functionCall":{"name":"view_cart","args":{}},"thoughtSignature":"sig_xyz_123"}]}}],"usageMetadata":{"promptTokenCount":12,"candidatesTokenCount":5,"totalTokenCount":17}}\n\n'
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    async def _run_gemini():
        provider = GeminiProvider(
            api_key="dummy-test-key",
            max_retries=1,
            transport=httpx.MockTransport(_gemini_handler),
        )
        tools = [
            MCPToolDescriptor(
                name="view_cart",
                description="View cart",
                input_schema={"type": "object", "properties": {}, "title": "Args"},
            )
        ]
        chunks = [
            ch
            async for ch in provider.stream_turn(
                system_prompt="You are Genie.",
                messages=[{"role": "user", "content": "show cart"}],
                tools=tools,
            )
        ]
        final = chunks[-1]
        assert final.tool_calls and final.tool_calls[0].name == "view_cart"
        assert final.tool_calls[0].thought_signature == "sig_xyz_123"
        assert final.usage.total_tokens == 17

        # Verify history serialization echoes thoughtSignature cleanly
        gem_contents = provider._to_gemini_contents(
            [
                {"role": "user", "content": "show cart"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"id": "1", "name": "view_cart", "arguments": {}, "thought_signature": "sig_xyz_123"}
                    ],
                },
                {"role": "tool", "name": "view_cart", "content": {"subtotal": 0}},
            ]
        )
        assert gem_contents[1]["parts"][0]["thoughtSignature"] == "sig_xyz_123"

    asyncio.run(_run_gemini())
    assert gemini_attempts["count"] == 2
    assert "parametersJsonSchema" in seen_payloads[-1]["tools"][0]["functionDeclarations"][0]

    # Verify Groq/OpenRouter streaming accumulation & upstream HTTP 500 error event inside /api/genie/chat
    def _failing_groq_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "upstream down"})

    failing_provider = OpenAICompatibleProvider(
        provider_name="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key="gsk-test-key",
        model_name="llama-3.3-70b-versatile",
        max_retries=0,
        transport=httpx.MockTransport(_failing_groq_handler),
    )

    from app.main import create_app

    app = create_app(db=seeded_mock_db, settings=genie_settings, llm_provider=failing_provider)
    import threading
    import time
    import socket
    import uvicorn

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    scoped = genie_settings.model_copy(
        update={
            "mcp_issuer_url": f"http://127.0.0.1:{port}",
            "mcp_resource_server_url": f"http://127.0.0.1:{port}/mcp",
        }
    )
    app.state.settings = scoped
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
                json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
            ).json()["token"]
            st, evs, done = chat_sse_via_client(cli, tok, "veg lunch")
            assert st == 200
            assert any(e["event"] == "error" for e in evs)
            assert done["status"] == "error"
    finally:
        server.should_exit = True
        th.join(timeout=5)
