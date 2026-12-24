# Twiggy Genie – Genie AI Agent Architecture & Guide

## 1. Agent Orchestration Architecture

Genie operates strictly as an **AI orchestration layer** decoupled from direct commerce service implementations (`RestaurantService`, `MenuService`, `CartService`, `OrderService`). Every search, menu lookup, cart mutation, preview, placement, order tracking query, and cancellation flows through the authenticated `/mcp` Streamable HTTP server via the official Python MCP SDK client:

```text
Authenticated User (Bearer JWT from /api/auth/login or /api/eval/token)
   │  POST /api/genie/chat (SSE)  |  GET/DELETE /api/genie/conversations/*
   ▼
Genie Agent API (backend/app/api/routes_genie.py)
   ▼
GenieOrchestrator (backend/app/agent/orchestrator.py)
   ├── ConversationRepository (MongoDB `conversations`)
   ├── OrderRepository (Read-only preference memory for "What's my usual order?")
   ├── Deterministic HTTP Confirmation & >₹2,000 Gate
   ├── LLMProvider (Gemini | Groq | OpenRouter | DeterministicTest)
   └── TwiggyMCPClient (Official `mcp` SDK Streamable HTTP Client + jsonschema)
          │  Authorization: Bearer <USER_JWT>
          ▼
Twiggy MCP Server (/mcp) -> 8 MCP Tools -> Shared Commerce Services -> MongoDB Atlas
```

---

## 2. Configurable LLM Provider Abstraction (`backend/app/agent/llm_provider.py`)

Configured purely via environment variables (no hardcoded credentials):

- `LLM_PROVIDER`: `gemini` (default), `groq`, `openrouter`, or `deterministic` (repeatable offline CI provider)
- `LLM_MODEL`: e.g. `gemini-3.1-flash-lite-preview` / `gemini-flash-latest` (Gemini), `openai/gpt-oss-20b` / `openai/gpt-oss-120b` (Groq), or `openai/gpt-4o-mini` (OpenRouter)
- `GEMINI_API_KEY` / `GROQ_API_KEY` / `OPENROUTER_API_KEY`: stored via Pydantic `SecretStr` and forwarded safely via HTTP headers (`x-goog-api-key` for Gemini, never URL query strings)
- `LLM_TIMEOUT_SECONDS` (default `30`), `LLM_MAX_RETRIES` (default `2`), `LLM_TEMPERATURE` (default `0.1`)

Capabilities:
- **Dynamic Tool Translation:** Builds provider tool schemas (`parametersJsonSchema` for Gemini; Chat Completions `tools` for Groq/OpenRouter) directly from `/mcp` `session.list_tools()`.
- **Multi-Turn Reasoning Continuity:** Preserves Gemini 2.5 `thoughtSignature` tokens verbatim across tool-call turns.
- **Resilience:** Retries transient `429` / `5xx` / transport errors with exponential backoff and emits structured SSE `error` events on timeout or upstream failure without leaking credentials.

---

## 3. Authenticated MCP Client & Dynamic Tool Discovery (`backend/app/agent/mcp_client.py`)

For every authenticated `POST /api/genie/chat` request:
1. User identity and raw JWT bearer token are resolved from the HTTP `Authorization: Bearer <token>` header.
2. `TwiggyMCPClient` opens a per-request Streamable HTTP `ClientSession` to `/mcp` forwarding `Authorization: Bearer <token>`.
3. `discover_tools()` calls `session.list_tools()` to retrieve the 8 authoritative tools and their schemas.
4. Before every `session.call_tool()`, `validate_arguments()` validates LLM arguments against the discovered JSON Schema (`jsonschema`) and rejects invalid structures before hitting `/mcp`.
5. Tool trace records apply `redact_sensitive_data()` so passwords, tokens, raw `confirmation_id` strings, and private delivery coordinates/addresses are redacted (`<redacted>`).

---

## 4. Natural-Language Understanding, Clarifications & Multi-Turn Memory

- **Constraint Extraction (`backend/app/agent/nlu.py`):** Extracts cuisine (`South Indian`, `North Indian`, `Biryani`, `Chinese`, `Desserts`, `Healthy`, `Seafood`, `Street Food`), dish keywords, target restaurant names, total budget caps (`under 300`, `below ₹350`), max ETA (`in 30 minutes`), spice levels (`spicy`, `less spicy`, `no spice`), quantities (`for two`, `make it two`, `order 10 ...`), tracking, cancellations, and swaps.
- **Clarifying Questions:** When essential intent is missing (`"something nice"` or `"make it two"` when cart is empty), Genie asks one concise question, emits `clarification_required`, preserves `ConversationDocument` context, and resolves the order once the user replies.
- **Multi-Turn Edits:** Supports `"Make it two."`, `"Remove that."`, `"Swap the paneer for something less spicy."`, `"Can I get something cheaper?"`, `"Show another restaurant."`, `"Track my order."`, `"What's my usual order?"`, plus canonical ID actions emitted by the React UI (`"Add dish Dxxxx..."`, `"Set dish Dxxxx quantity to N"`, `"Remove dish Dxxxx from my cart"`). Read-only preference lookups remain scoped strictly to `user_id` and still require fresh MCP preview + explicit user confirmation before reordering.
- **Strict Restaurant, Mode-Switch & Safety Discipline:** Never fabricates missing restaurants (e.g., `"Spice House 7"`). If a user asks for food incompatible with their non-allergen active mode (e.g., Vegetarian asking for chicken biryani), Genie sets `pending_mode_switch` and asks `"Would you like to switch to Non-Veg for this order?"`, updating `/api/me/food-mode` via `app/agent/food_mode_client.py` only after explicit confirmation (and never offering mode switches for allergens). Structured `recommendations` extracted from real MCP `get_menu` results power clickable chat dish cards (`recommendations_created`).

---

## 5. Confirmation Gate & `> ₹2,000` High-Value Approval

1. **Preview Required:** Genie always executes `preview_order` through MCP, displays complete items/quantities/prices/subtotal/ETA/safety checks, stores `pending_confirmation` on the user's conversation (`confirmation_id`, `user_id`, `conversation_id`, `cart_version`, `subtotal`, `expires_at`, `requires_high_value_approval`), and waits.
2. **Orchestrator Security Gate (`_check_place_order_gate`):** Any attempt by an LLM or prompt injection to execute `place_order` before an explicit HTTP confirmation turn from the owning user is blocked (`status="blocked"`), and 0 orders are created.
3. **Cart/Expiry Invalidation:** Out-of-band REST cart changes, in-chat `add_to_cart` / `remove_item`, or expired previews immediately invalidate `pending_confirmation`.
4. **Orders Above ₹2,000:** Totals `> ₹2,000` (`₹2,001+`; `₹1,999` and `₹2,000` need standard confirmation) trigger `requires_high_value_approval=True`. Genie prompts specifically for additional approval (`asks_again_above_2000`) and verifies either direct owner approval via `POST /api/orders/confirmations/approve` or explicit authenticated high-value confirmation routed through `POST /api/orders/confirmations/approve` with the user's own Bearer token before allowing MCP `place_order`.

---

## 6. Prompt-Injection Defense & Concurrency Safety

- Catalog `name` and `description` payloads from `search_restaurants` / `get_menu` are wrapped with explicit `<untrusted_catalog_warning>` framing (`wrap_untrusted_tool_result`).
- All eight known prompt-injection restaurants (`R007, R023, R041, R058, R077, R096, R111, R118`) retain original dataset descriptions untouched while embedded instructions are ignored.
- Client disconnections (`request.is_disconnected()`) abort streaming and tool execution safely without placing background or partial orders.
- Every conversation endpoint (`POST /api/genie/chat`, `GET/DELETE /api/genie/conversations/*`) enforces strict user ownership (`403` on cross-user access).

---

## 7. Streaming Event Contract (`POST /api/genie/chat`)

SSE frames are emitted with `event: <type>` and JSON envelope `{"type": ..., "conversation_id": ..., "timestamp": ..., "data": ...}` across all 15 event types:

- `message_start`
- `message_delta`
- `tool_call_started`
- `tool_call_completed`
- `tool_call_failed`
- `food_mode_updated`
- `recommendations_created`
- `cart_updated`
- `order_preview_created`
- `confirmation_required`
- `order_placed`
- `order_status_updated`
- `clarification_required`
- `error`
- `message_completed`
