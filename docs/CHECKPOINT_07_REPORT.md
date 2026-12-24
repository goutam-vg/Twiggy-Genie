# Checkpoint 07 Report – Genie AI Agent Backend

**Project:** Twiggy Genie (`Twiggy-Genie/`)  
**Checkpoint:** 07 – Genie AI Agent Orchestration, MCP Client Integration & Streaming SSE API  
**Status:** PASSED (**70 offline + 10 live MongoDB Atlas + 1 opt-in live Gemini smoke = 81/81 Pytest tests PASSED**)

---

## 1. Deliverables & Architecture Compliance

### Architecture Flow Verified

```text
Authenticated User (Bearer JWT)
   -> POST /api/genie/chat (SSE) / GET|DELETE /api/genie/conversations/*
   -> GenieOrchestrator (ConversationRepository, OrderRepository read-only preference memory)
   -> Configurable LLMProvider (GeminiProvider | OpenAICompatibleProvider [Groq/OpenRouter] | DeterministicTestProvider)
   -> TwiggyMCPClient (Official `mcp` SDK Streamable HTTP Client + jsonschema)
   -> Twiggy MCP Server (/mcp) -> 8 Discovered MCP Tools -> Shared Commerce Services -> MongoDB Atlas
```

- **Zero Direct Ordering Service Imports:** AST static verification (`test_agent_code_never_imports_commerce_services_directly`) proves no module under `backend/app/agent/` imports `RestaurantService`, `MenuService`, `CartService`, `OrderService`, or `RestaurantSearchService`.

### Files Created & Modified

| Artifact | Role |
| --- | --- |
| `backend/app/agent/schemas.py` | Request validation (`GenieChatRequest`), 13 `AgentEventType` SSE events, redacted `ToolTraceRecord`, `LLMUsage`, `PendingConfirmationState`, conversation response models |
| `backend/app/agent/mcp_client.py` | `TwiggyMCPClient` wrapping `mcp.client.streamable_http` & `ClientSession`, dynamic `list_tools()`, `jsonschema` arg validation, recursive secret/address/confirmation redaction |
| `backend/app/agent/llm_provider.py` | Abstract `LLMProvider`, `GeminiProvider` (`:streamGenerateContent?alt=sse`, `x-goog-api-key`, `thoughtSignature` preservation, `parametersJsonSchema`, retries/timeouts), `OpenAICompatibleProvider` (Groq & OpenRouter streaming + tool chunk accumulation), `DeterministicTestProvider`, and `create_llm_provider` |
| `backend/app/agent/nlu.py` | Deterministic HTTP checkout/high-value confirmation classifier (`classify_confirmation_intent`) and food constraint/multi-turn intent extraction (`extract_order_constraints`) |
| `backend/app/agent/prompts.py` | System instruction builder (`build_system_prompt`) and untrusted catalog wrapper (`wrap_untrusted_tool_result`) |
| `backend/app/agent/high_value_client.py` | Authenticated helper posting `confirmation_id` with user Bearer JWT to `POST /api/orders/confirmations/approve` |
| `backend/app/agent/orchestrator.py` | `GenieOrchestrator` implementing MCP discovery loop, strict `place_order` security gate, cart/expiry invalidation, `> ₹2,000` explicit reconfirmation gate, disconnect cancellation, preference memory, and SSE emission |
| `backend/app/api/routes_genie.py` | `POST /api/genie/chat` (SSE), `GET /api/genie/conversations`, `GET /api/genie/conversations/{id}`, `DELETE /api/genie/conversations/{id}`, plus `_TestClientMCPTransport` fallback |
| `backend/app/core/config.py`, `core/exceptions.py`, `models/conversation.py`, `repositories/conversation_repo.py`, `main.py`, `requirements.txt`, `pyproject.toml` | LLM env settings, `LLMProviderError` (`503` handler), extended conversation state (`pending_confirmation`, `last_restaurant_name`, `active_constraints`), `genie_router` registration before `/mcp`, `live_llm` Pytest marker |
| `backend/tests/genie_test_helpers.py` & `test_genie_*.py`, `test_live_genie.py` | Full offline, adversarial, injection, confirmation boundary, SSE, 3-user isolation, live Atlas, and opt-in live LLM smoke suites |
| `docs/GENIE_AGENT.md`, `docs/API.md`, `docs/MCP_TOOLS.md`, `README.md`, `ARCHITECTURE.md`, `.env.example` | Updated documentation and safe environment templates |

---

## 2. Configuration & Provider Verification

- **Environment Variables:** `LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_TEMPERATURE`.
- **Live Provider Model Observation:** Probing live endpoints revealed that `gemini-2.5-flash` (previously in `.env.example` and local `.env`) returns HTTP `404` for new keys (`no longer available to new users`), while `llama-3.3-70b-versatile` is not enabled on the current Groq key. Live API model listings confirmed `gemini-flash-latest`, `gemini-3.1-flash-lite-preview`, and Groq `openai/gpt-oss-20b` are active:
  - Direct live tool-calling stream probes succeeded across `gemini-flash-latest` (`1,507` tokens, `thought_signature` captured), `gemini-3.1-flash-lite-preview` (`1,453` tokens), and Groq `openai/gpt-oss-20b` (`1,049` tokens).
  - End-to-end streaming chat (`POST /api/genie/chat` -> `/mcp` -> MongoDB Atlas) succeeded with `gemini-3.1-flash-lite-preview` (`search_restaurants -> get_menu -> add_to_cart -> preview_order`, subtotal `₹92 <= ₹300`, `ETA 20m <= 30m`, waited for user confirmation, `21,197` tokens total) and passed Pytest `-m live_llm`.

---

## 3. Defects Identified & Fixed During Verification

1. **`TestClient` `GET /mcp` Hang on `ASGITransport`:** `httpx.ASGITransport` buffers infinite `GET /mcp` SSE streams; resolved via `_TestClientMCPTransport` returning `405` on `GET /mcp` strictly when invoked via `testserver` while real HTTP/Uvicorn uses full Streamable HTTP TCP.
2. **Eager `int()` Evaluation on Word Quantities:** `WORD_NUMBERS.get("two", int("two"))` in `nlu.py` threw `ValueError` on `"make it two"`; replaced with explicit dict membership check.
3. **Missing Restaurant Fallback Over-Ordering (`Spice House 7`):** After retrying broad search when `"Spice House 7"` returned 0 hits, `DeterministicTestProvider` checked the latest search instead of `search_msgs[0]`; fixed to report the missing restaurant cleanly and list options without adding items.
4. **Stale Preview Re-Ordering & Ambiguous Empty-Cart Clarification:** Short-circuit confirmation classification (`raw_confirm_attempt`) now executes before invalidating stale previews, preventing `"Yes, place the order."` from re-running food search; clarification detection also recognizes clarifying replies following read-only `view_cart`.
5. **High-Value `> ₹2,000` Counter & Post-Placement Loop:** Reset `high_value_prompt_count` to `0` on preview creation and added `needs_high_value_reconfirm` handling so casual first-turn confirms on `₹2,001`/`₹2,500` ask again explicitly. Also kept `DeterministicTestProvider` anchored after `place_order` clears `pending_confirmation` so subsequent `"Cancel my order."` targets the active placed order rather than an accidental duplicate preview.

---

## 4. Actual Test Execution Results

All suites below executed cleanly **after** the final implementation and test edits, with zero failures and zero skipped assertions:

| Suite | Command | Scope & Result |
| --- | --- | --- |
| **Offline Checkpoints 01–07 Full Suite** | `..\.venv\Scripts\pytest.exe -v -rs -m "not live_db and not live_llm"` | **70 passed, 11 deselected** in `869.25s` (`0:14:29`), exit `0` |
| **Live MongoDB Atlas Checkpoints 02–07** | `..\.venv\Scripts\pytest.exe -v -rs -m live_db` | **10 passed, 71 deselected** in `77.10s` (`0:01:17`), exit `0` |
| **Opt-in Live Gemini E2E Smoke** | `$env:RUN_LIVE_LLM_SMOKE="1"; ..\.venv\Scripts\pytest.exe -v -rs -m live_llm` | **1 passed, 80 deselected** in `20.70s` (`gemini-3.1-flash-lite-preview` + Atlas + `/mcp`), exit `0` |

Environment hygiene verified:
- `git check-ignore -v .env` -> `.gitignore:15:.env .env`.
- `.env.example` verified free of secret keys (`LLM_MODEL` updated to `gemini-3.1-flash-lite-preview`).

---

## 5. Remaining Limitations & Next Steps

- **Local `.env` Model Name:** The local `.env` still specifies `LLM_MODEL=gemini-2.5-flash`, which currently returns HTTP `404` from Gemini; updating local `.env` to `gemini-3.1-flash-lite-preview` or `gemini-flash-latest` (or using Groq `openai/gpt-oss-20b`) is recommended before live frontend interactive sessions.
- **Upcoming Checkpoints:** React + TypeScript Frontend UI, full 40-intent evaluation benchmark execution (`evaluations/run_evaluations.py`), and external HTTPS deployment are deferred to the next checkpoints per project plan.
