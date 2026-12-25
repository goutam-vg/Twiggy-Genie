# Twiggy Genie – System Architecture

## 1. High-Level Architecture

Twiggy Genie enforces a single authoritative business-logic and security boundary shared across REST endpoints, the remote Streamable HTTP MCP server (`/mcp`), and the Genie AI Agent:

```mermaid
flowchart TD
    Clients["React + TypeScript Web App (/frontend)"] --> API["FastAPI REST API (/api/*)"]
    Clients --> GenieAPI["Genie Agent SSE API (/api/genie/*)"]
    GenieAPI --> Genie["GenieOrchestrator + LLM Provider + ConversationRepository"]
    Genie -->|Official MCP Client| MCP["FastMCP Streamable HTTP (/mcp)"]
    MCPClients["MCP Inspector / Claude Desktop / Cursor"] --> MCP
    MCP --> Auth["Auth Middleware & TwiggyTokenVerifier (AuthService: JWT + Argon2id + Revocations)"]
    API --> Auth
    GenieAPI --> Auth
    MCP --> Services["Authoritative Commerce Services"]
    API --> Services
    Services --> Eligibility["EligibilityService (Diet + Allergens)"]
    Services --> ETA["ETAService (Haversine + City-Centre Fallback)"]
    Services --> Catalog["RestaurantService / MenuService / RestaurantSearchService"]
    Services --> Cart["CartService (Single-Restaurant + Optimistic Version)"]
    Services --> Orders["OrderService (Preview + Hashed Confirmation + Atomic Placement)"]
    Sim["OrderSimulatorService & CLI Worker"] --> Repos
    Services --> Repos["MongoDB Repositories (8 Collections)"]
    Repos --> Atlas["MongoDB Atlas (Transactions + Compound & Text Indexes)"]
```

---

## 2. Layered Backend Boundaries

| Layer | Directory | Responsibility |
| --- | --- | --- |
| **Genie Agent** | `backend/app/agent/` | LLM provider abstraction (`Gemini`/`Groq`/`OpenRouter`/`Deterministic`), NLU, multi-turn `GenieOrchestrator`, confirmation & `> ₹2,000` gate, real `TwiggyMCPClient` (`/mcp`) |
| **API Routes** | `backend/app/api/` | HTTP request parsing, SSE `/api/genie/chat` streaming, bearer token extraction, dependency injection, exception-to-HTTP mapping |
| **MCP Server** | `backend/app/mcp/` | Official Python MCP SDK `FastMCP` Streamable HTTP transport (`/mcp`), `TwiggyTokenVerifier`, `TransportSecuritySettings`, 8 typed tools delegating to `services/` |
| **Schemas** | `backend/app/schemas/` | Strict Pydantic v2 input/output contracts (`extra="forbid"`) |
| **Services** | `backend/app/services/` | All domain business rules, ETA calculations, eligibility enforcement, cart versioning, order confirmation, lifecycle transitions |
| **Repositories** | `backend/app/repositories/` | Parameterized PyMongo queries, unique constraint enforcement, atomic conditional updates |
| **Models & DB** | `backend/app/models/`, `backend/app/database/` | Canonical MongoDB schemas, connection manager, 30 explicit indexes (excluding `_id_`), idempotent seeding |

---

## 3. Data Model (8 Collections)

- `users`: registered and `/api/eval/token` isolated users (`id`, lowercase `email`, Argon2id `password_hash`, `role`, `profile`).
- `restaurants`: 120 official dataset restaurants (`R001`–`R120`), preserving `is_open` and original `description` verbatim. Text index intentionally covers only `name` and `cuisine` so prompt-injection text in `description` cannot influence search.
- `dishes`: 3,000 official dataset dishes (`D0001`–`D3000`), keyed strictly by `id` because 882 dishes share names within the same restaurant. Preserves `spice_level` `0..5`.
- `carts`: one cart per `user_id` (`uq_carts_user_id`), single-restaurant binding, optimistic `version` incremented on every change.
- `order_confirmations`: SHA-256 `confirmation_hash`, `user_id`, `cart_version`, `cart_snapshot`, `subtotal`, `requires_high_value_approval`, `high_value_approved`, atomic `consumed`, `expires_at`.
- `orders`: immutable item/price snapshots, `status` lifecycle state, `status_history[]`, `confirmation_hash` unique index, `eta_minutes`, `eta_is_estimate`.
- `conversations`: multi-turn Genie conversation history, redacted tool traces, `pending_clarification`, `pending_confirmation`, active restaurant, and extracted constraints scoped strictly per `user_id`.
- `token_revocations`: revoked JWT `jti` entries with TTL auto-cleanup.

---

## 4. ETA Calculation Methodology

```text
Delivery ETA = Dish prep_minutes + ceil((HaversineDistance_km / avg_speed_kmph) * 60)
```

- When `delivery_lat` and `delivery_lng` are stored on the user's profile (`has_exact_coordinates=true`), exact coordinates are used (`is_estimate=false`).
- When coordinates are absent (such as `/api/eval/token` users), `ETAService` falls back deterministically to the city-centre coordinates of the user's profile city (`Bengaluru: 12.9716, 77.5946`, `Mumbai: 19.0760, 72.8777`, `Delhi: 28.6139, 77.2090`, `Hyderabad: 17.3850, 78.4867`, `Chennai: 13.0827, 80.2707`, `Pune: 18.5204, 73.8567`) and sets `eta_is_estimate=true` with an explicit assumption string.

---

## 5. Cart, Eligibility & Checkout Policies

1. **Dietary & Allergen Enforcement:** Checked in catalog search, menu annotation, `add_to_cart`, `update_item`, `preview_order`, and `place_order`. Missing or ambiguous allergen data is rejected conservatively when the user has allergen restrictions.
2. **Single-Restaurant Cart Policy:** Adding an item from a different restaurant is rejected (`409`) unless `clear_existing=true` is explicitly specified. Items are never silently discarded.
3. **Authoritative Closed-Restaurant Rejection:** `is_open=false` is enforced both when adding/updating cart items and again during `preview_order` and `place_order` so a restaurant that closes after cart insertion cannot accept orders.
4. **Order Confirmation Security:** `place_order` requires a valid, unexpired, single-use, user-owned `confirmation_id` matching the current `cart_version` and catalog prices. Orders above ₹2,000 require explicit high-value approval (`approve_high_value`). Confirmation consumption, order insert, and cart clear execute atomically inside a MongoDB Atlas transaction.

---

## 6. Order Lifecycle & Cancellation Policy

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    PLACED --> CANCELLED: User Cancel Permitted
    ACCEPTED --> CANCELLED: User Cancel Permitted
    PREPARING --> CANCELLED: User Cancel Permitted
```

- **Cancellation Policy:** Allowed while `status` is `PLACED`, `ACCEPTED`, or `PREPARING`; rejected (`409`) once `OUT_FOR_DELIVERY`, `DELIVERED`, or already `CANCELLED`.
- **Simulator:** `OrderSimulatorService` uses atomic conditional `find_one_and_update` keyed on `(id, current_status)` so concurrent workers cannot emit duplicate transitions. `backend/scripts/simulate_orders.py` supports deterministic single-order stepping (`--order-id`), batch cron sweeps (`--once`), and worker loops (`--watch`).

---

## 7. MCP Streamable HTTP Integration (`/mcp`)

- **SDK & Transport:** Uses the official Python MCP SDK (`mcp.server.fastmcp.FastMCP`) configured with `streamable_http_path="/mcp"` and mounted onto FastAPI at `"/"` after REST routers (preventing `307` trailing-slash redirects on `/mcp`). FastAPI's `lifespan` wraps `mcp_server.session_manager.run()` alongside MongoDB initialization and cleanup.
- **Request-Scoped Authentication:** `TwiggyTokenVerifier` delegates every bearer token check directly to `AuthService.authenticate_token` (JWT signature, expiry, `token_revocations`, active user). `AuthSettings` enforces `required_scopes=["twiggy:user"]` with `validate_token_resource=False` so `/api/eval/token` and `/api/auth/login` JWTs work unmodified. Tool handlers call `resolve_authenticated_user()` using `get_access_token()` — never storing a global `current_user` or accepting `user_id` from tool arguments.
- **Transport Security & CORS:** `TransportSecuritySettings` enables DNS-rebinding protection using configurable `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS`. `CORSMiddleware` exposes `Mcp-Session-Id` and `Mcp-Protocol-Version` headers for browser-based MCP Inspector workflows.
- **Eight Authoritative Tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order` expose typed Pydantic structured outputs and accurate `ToolAnnotations`, while routing every read and mutation through the shared commerce services. See [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md).

---

## 8. Genie AI Agent Integration (`/api/genie/*`)

- **Strict MCP Orchestration:** Genie never imports `RestaurantService`, `MenuService`, `CartService`, or `OrderService`; all food search, menu inspection, cart additions/views, previews, placements, tracking, and cancellations invoke `/mcp` via `TwiggyMCPClient`.
- **Confirmation & `> ₹2,000` Enforcement:** Orchestrator persists `pending_confirmation` on `conversations` (`user_id`, `conversation_id`, `cart_version`, `expires_at`), clears it on any cart edit, blocks LLM `place_order` calls lacking explicit user HTTP confirmation, and routes genuine high-value (`> ₹2,000`) approvals through `POST /api/orders/confirmations/approve` with the user's Bearer JWT. See [docs/GENIE_AGENT.md](docs/GENIE_AGENT.md).

---

## 9. React + TypeScript Frontend Layer (`/frontend`)

- **Strict MCP Ordering Discipline:** The React application renders Home, Explore, Menu, Orders, and Profile views via read/profile/cancel REST routes, while executing every dish addition (`"Add via Genie"`), cart quantity update (`+`/`-`), item removal, order preview confirmation, and preview cancellation conversationally through `POST /api/genie/chat` SSE + real `/mcp` tools (`GenieContext`).
- **Session & High-Value Safeguards:** Stores per-tab bearer tokens strictly in `sessionStorage` + React memory (never `localStorage`), clears stale order previews automatically upon cart or profile updates, and enforces a separate deliberate two-step `HighValueApprovalDialog` modal before unlocking checkout above `₹2,000`. See [docs/FRONTEND.md](docs/FRONTEND.md).

---

## 10. Production Deployment Architecture

- **Persistent Container Backend ([`backend/Dockerfile`](backend/Dockerfile), [`render.yaml`](render.yaml)):** Deployed on Render (`https://twiggy-genie-backend-m955.onrender.com`, MCP at `/mcp`) as a single Uvicorn process (`uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`) over HTTPS so in-memory `FastMCP` `Mcp-Session-Id` state and long-lived SSE streams remain consistent across `/mcp` and `/api/genie/chat`.
- **Static SPA Frontend ([`frontend/vercel.json`](frontend/vercel.json)):** Deployed on Vercel (`https://twiggy-genie-frontend-kappa.vercel.app`) with Vite client-side router rewrites to `/index.html`, communicating over `VITE_API_BASE_URL` with strict production `CORS_ORIGINS`, `MCP_ALLOWED_HOSTS`, and `MCP_ALLOWED_ORIGINS` allowlists. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
