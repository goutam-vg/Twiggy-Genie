# Twiggy Genie – MCP Server & Tool Specification (`/mcp`)

## 1. Overview & Architecture

Twiggy Genie exposes an authenticated **Model Context Protocol (MCP)** server built on the **official Python MCP SDK** (`mcp==1.30.0`, `mcp.server.fastmcp.FastMCP`) over **Streamable HTTP** at exact endpoint `/mcp`.

All eight MCP tools call the exact same authoritative commerce services (`RestaurantSearchService`, `MenuService`, `CartService`, `OrderService`, `EligibilityService`, `ETAService`) used by the FastAPI REST endpoints and MongoDB Atlas repositories.

> **Genie Agent Reuse:** The internal Genie AI Agent (`POST /api/genie/chat`, see [GENIE_AGENT.md](GENIE_AGENT.md)) connects to this exact `/mcp` server via `TwiggyMCPClient` (`mcp.client.session.ClientSession` + `streamable_http_client`), dynamically discovers all 8 tools via `list_tools()`, validates LLM arguments against the discovered schemas, and forwards each user's Bearer JWT without bypassing MCP.

```text
External MCP Client (MCP Inspector / Cursor / Claude Desktop / Genie Agent)
   │  HTTPS/HTTP Streamable HTTP (/mcp) + Authorization: Bearer <JWT>
   ▼
FastAPI + FastMCP (/mcp, session_manager.run())
   ├── TransportSecuritySettings (DNS-rebinding Host + Origin validation)
   ├── TwiggyTokenVerifier -> AuthService.authenticate_token()
   └── 8 Registered Commerce Tools -> Shared Services -> MongoDB Atlas
```

---

## 2. Transport, Endpoint & Session Lifecycle

- **Endpoint:** `http://127.0.0.1:8000/mcp` (or `https://twiggy-genie-backend-m955.onrender.com/mcp` in production)
- **Transport:** MCP Streamable HTTP (`POST /mcp` JSON-RPC requests/SSE responses, `GET /mcp` SSE stream, `DELETE /mcp` session termination)
- **Mount Strategy:** `mcp_server.streamable_http_app()` is configured with `streamable_http_path="/mcp"` and mounted at `"/"` after REST routers, avoiding `307` trailing-slash redirects on `/mcp`.
- **Lifespan Management:** FastAPI's `lifespan` wraps `mcp_server.session_manager.run()` cleanly alongside MongoDB Atlas client initialization and shutdown.
- **CORS & Browser Inspector Headers:** `CORSMiddleware` allows configured origins (default includes `http://localhost:5173`, `http://localhost:6274`, `http://127.0.0.1:6274`) and explicitly exposes `Mcp-Session-Id` and `Mcp-Protocol-Version`.
- **DNS-Rebinding Protection:** `TransportSecuritySettings` validates `Host` (`MCP_ALLOWED_HOSTS`, returning `421` if rejected) and `Origin` (`MCP_ALLOWED_ORIGINS`, returning `403` if rejected).

---

## 3. Authentication & User Isolation

Every `/mcp` request is authenticated via HTTP header:

```text
Authorization: Bearer <jwt_token>
```

1. **Unified Token Compatibility:** Tokens issued by `POST /api/eval/token`, `POST /api/auth/register`, and `POST /api/auth/login` work directly with `/mcp`.
2. **Per-Request Verification:** `TwiggyTokenVerifier` delegates directly to `AuthService.authenticate_token()`, verifying JWT signature, expiration, `token_revocations` status, and user existence. Unauthorized or revoked tokens receive HTTP `401` (`WWW-Authenticate: Bearer ...`).
3. **Request-Scoped Identity:** Every tool calls `resolve_authenticated_user()` via MCP `get_access_token()`. There is no global `current_user` state, and no tool accepts a caller-supplied `user_id` parameter.
4. **Session Hijack Resistance:** `Mcp-Session-Id` lookups are rejected (`404`) when presented without matching valid session/authentication context, and cross-user object access raises `ToolError`.

### Quick Test Token Acquisition

```powershell
$token = (Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}').token
```

---

## 4. Eight Official MCP Tools

All domain validation errors (`AuthError`, `ConfirmationError`, `ConflictError`, `EligibilityError`, `ForbiddenAccessError`, `NotFoundError`, `ValueError`) are converted to clean MCP `ToolError` messages without leaking stack traces, database URIs, or secrets.

### Tool Summary & Annotations

| # | Tool Name | `readOnlyHint` | `destructiveHint` | `idempotentHint` | Purpose |
| --- | --- | :---: | :---: | :---: | --- |
| 1 | `search_restaurants` | `true` | `false` | `true` | Search catalog restaurants using authenticated profile & ETA |
| 2 | `get_menu` | `true` | `false` | `true` | Retrieve restaurant menu with unique `dish_id` and per-dish eligibility |
| 3 | `add_to_cart` | `false` | `false` | `false` | Add dish by `dish_id` with diet/allergen/open/restaurant validation |
| 4 | `view_cart` | `true` | `false` | `true` | Inspect authenticated user's cart, items, subtotal, version, validation |
| 5 | `preview_order` | `false` | `false` | `false` | Revalidate cart & generate single-use hashed `confirmation_id` |
| 6 | `place_order` | `false` | `true` | `false` | Atomically consume `confirmation_id` and create immutable order |
| 7 | `track_order` | `true` | `false` | `true` | Track specific `order_id` or user's latest active order |
| 8 | `cancel_order` | `false` | `true` | `false` | Cancel eligible user-owned order (`PLACED`/`ACCEPTED`/`PREPARING`) |

---

### 4.1 `search_restaurants`

Search catalog restaurants matching the authenticated user's dietary and allergen restrictions. Defaults `city` to the authenticated user's profile city and `only_open` to `True`. Never searches `restaurant.description` (mitigating prompt injection).

- **Input Schema:**
  - `query: string | null = null` — Search term for restaurant name, cuisine, or dish name
  - `city: string | null = null` — City filter (defaults to user profile city)
  - `cuisine: string | null = null` — Cuisine filter (e.g., `South Indian`, `Biryani`)
  - `max_price: int | null = null` (`> 0`) — Maximum eligible dish price in INR
  - `min_rating: float | null = null` (`0.0..5.0`) — Minimum restaurant rating
  - `max_eta_minutes: int | null = null` (`> 0`) — Maximum estimated delivery ETA (minutes)
  - `spice_level: int | null = null` (`0..5`) — Exact dish spice level
  - `min_spice: int | null = null` (`0..5`) — Minimum dish spice level
  - `max_spice: int | null = null` (`0..5`) — Maximum dish spice level
  - `only_open: bool | null = true` — `true` open only, `false` closed only, `null` all
  - `limit: int = 20` (`1..50`) — Maximum results
- **Structured Output (`SearchRestaurantsOutput`):**
  `city_searched`, `applied_diet`, `applied_allergens`, `total`, `restaurants: RestaurantSummary[]`, `untrusted_content_notice`.

---

### 4.2 `get_menu`

Retrieve a restaurant's menu using its canonical `restaurant_id` (`^R\d{3}$`). Because 882 dataset dishes share names within the same restaurant, items are keyed explicitly by `dish_id` (`D0001`–`D3000`).

- **Input Schema:**
  - `restaurant_id: string` (required, pattern `^R\d{3}$`, e.g. `"R001"`)
  - `eligible_only: bool = false` — Filter strictly to profile-compatible dishes
  - `max_price: int | null = null` (`> 0`)
  - `min_spice: int | null = null` (`0..5`)
  - `max_spice: int | null = null` (`0..5`)
  - `query: string | null = null` — Dish name filter
- **Structured Output (`GetMenuOutput`):**
  `restaurant: RestaurantDocument`, `eta_assumption`, `eta_is_estimate`, `travel_minutes`, `distance_km`, `total_dishes`, `eligible_dishes`, `dishes: MCPMenuDishItem[]` (`dish_id`, `restaurant_id`, `name`, `price`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `prep_minutes`, `rating`, `eligible`, `ineligibility_reasons`, `eta_minutes`, `eta_is_estimate`), `untrusted_content_notice`.

---

### 4.3 `add_to_cart`

Add an eligible dish to the authenticated user's single-restaurant cart using unique `dish_id` (`^D\d{4}$`). Enforces open restaurant (`is_open=true`), dietary compatibility, normalized allergens (conservatively rejecting unknown allergen state), quantity bounds, and single-restaurant cart policy.

- **Input Schema:**
  - `dish_id: string` (required, pattern `^D\d{4}$`, e.g. `"D0004"`)
  - `quantity: int = 1` (`1..50`)
  - `clear_existing: bool = false` — Set `true` to explicitly clear an existing cart before adding (required when adding from a different restaurant)
- **Structured Output (`CartToolOutput`):**
  `id`, `restaurant_id`, `restaurant_name`, `items`, `version`, `subtotal`, `item_count`, `estimated_prep_minutes`, `eta`, `is_valid`, `validation_errors`, `updated_at`.

---

### 4.4 `view_cart`

Return the authenticated user's cart with server-computed item totals, subtotal, cart version, ETA estimate, and live validation status against the user's current profile and catalog.

- **Input Schema:** `{}` (no parameters; owner resolved strictly from bearer token)
- **Structured Output (`CartToolOutput`):** Same fields as `add_to_cart`.

---

### 4.5 `preview_order`

Revalidate the user's cart against current restaurant `is_open`, dietary rules, normalized allergens, and catalog prices, and generate a cryptographically random, single-use, 10-minute expiring `confirmation_id` stored as a SHA-256 hash in `order_confirmations`. Does **not** place an order.

- **Input Schema:** `{}`
- **Structured Output (`PreviewOrderOutput`):**
  `confirmation_id`, `expires_at`, `restaurant_id`, `restaurant_name`, `city`, `items`, `subtotal`, `total`, `cart_version`, `delivery_address`, `eta`, `requires_high_value_approval`, `high_value_approved`, `safety_checks: string[]`.

---

### 4.6 `place_order`

Atomically consume a valid `confirmation_id` inside a MongoDB transaction (when supported), create an immutable order snapshot in `orders`, and clear the cart. Rejects missing, invalid, expired, cross-user, or already-used confirmations, modified carts (`cart_version` / price drift), closed restaurants, and orders with `subtotal > 2000` missing genuine explicit user approval.

- **Input Schema:**
  - `confirmation_id: string` (required, `min_length=16`)
- **High-Value (`> ₹2,000`) Security Rule:** The LLM cannot approve orders above ₹2,000 via MCP arguments. When `requires_high_value_approval=true`, the user must explicitly approve via `POST /api/orders/confirmations/approve` (`{"confirmation_id": "..."}`) before `place_order` is invoked.
- **Structured Output (`OrderToolOutput`):**
  `id`, `restaurant_id`, `restaurant_name`, `city`, `items`, `subtotal`, `total`, `status`, `status_history`, `delivery_address`, `delivery_lat`, `delivery_lng`, `eta_minutes`, `eta_is_estimate`, `cart_version`, `high_value_approved`, `cancelled_at`, `cancellation_reason`, `created_at`, `updated_at`, `selection_note`.

---

### 4.7 `track_order`

Track an order owned by the authenticated user.

- **Documented Default Policy:** When `order_id` is omitted, returns the user's most recent active order (`PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`) if one exists, otherwise their most recent order overall (`selection_note` explains which was selected), or raises `ToolError` if the user has no orders.
- **Input Schema:**
  - `order_id: string | null = null`
- **Structured Output (`OrderToolOutput`):** Same fields as `place_order`.

---

### 4.8 `cancel_order`

Cancel an order owned by the authenticated user if its lifecycle state permits (`PLACED`, `ACCEPTED`, or `PREPARING`). Rejects cancellation once `OUT_FOR_DELIVERY`, `DELIVERED`, or already `CANCELLED`.

- **Input Schema:**
  - `order_id: string` (required, `min_length=4`)
  - `reason: string | null = null` (`max_length=300`)
- **Structured Output (`OrderToolOutput`):** Updated order document (`status="CANCELLED"`, `cancelled_at`, `cancellation_reason`, `status_history`).

---

## 5. Real Tool-Call Examples (MCP Inspector CLI)

Assuming Uvicorn is running on `http://localhost:8000` and `$token` holds the bearer JWT from `POST /api/eval/token`:

```powershell
# 1. Discover all 8 tools
npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http --header "Authorization: Bearer $token" --method tools/list

# 2. Search restaurants
npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http --header "Authorization: Bearer $token" --method tools/call `
  --tool-name search_restaurants --tool-arg max_price=350 --tool-arg max_eta_minutes=40

# 3. Get menu for R001
npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http --header "Authorization: Bearer $token" --method tools/call `
  --tool-name get_menu --tool-arg restaurant_id=R001 --tool-arg eligible_only=true

# 4. Add dish D0004 (Rava Upma, ₹286, veg, peanut-free) to cart
npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http --header "Authorization: Bearer $token" --method tools/call `
  --tool-name add_to_cart --tool-arg dish_id=D0004 --tool-arg quantity=1

# 5. View cart & preview order
npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http --header "Authorization: Bearer $token" --method tools/call `
  --tool-name preview_order

# 6. Place order using the returned confirmation_id
npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http --header "Authorization: Bearer $token" --method tools/call `
  --tool-name place_order --tool-arg "confirmation_id=<CONFIRMATION_ID>"
```

### Browser MCP Inspector UI

Start the inspector UI and connect with **Transport Type: `Streamable HTTP`**, **URL: `http://localhost:8000/mcp`**, and **Custom Header `Authorization: Bearer <TOKEN>`**:

```powershell
npx @modelcontextprotocol/inspector
```

Default `CORS_ORIGINS` and `MCP_ALLOWED_ORIGINS` already permit `http://localhost:6274` and `http://127.0.0.1:6274`.

---

## 6. External Client Configuration (Cursor, Claude Code, Claude Desktop)

### Cursor (`.cursor/mcp.json`)

Cursor natively supports remote Streamable HTTP URLs and HTTP headers:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer ${env:TWIGGY_MCP_TOKEN}"
      }
    }
  }
}
```

(Replace `http://localhost:8000/mcp` with your deployed HTTPS URL such as `https://<your-domain>/mcp` in production.)

### Claude Code CLI

```bash
claude mcp add --transport http twiggy-genie http://localhost:8000/mcp \
  --header "Authorization: Bearer $TWIGGY_MCP_TOKEN"
```

### Claude Desktop (`claude_desktop_config.json`)

For local `claude_desktop_config.json` setups on Windows/macOS where remote URL + custom Bearer headers are bridged over stdio, use `mcp-remote`:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "http://localhost:8000/mcp",
        "--header",
        "Authorization: Bearer YOUR_EVAL_OR_LOGIN_JWT"
      ]
    }
  }
}
```

> **Note:** On deployed environments, expose `/mcp` over HTTPS and update `MCP_ISSUER_URL`, `MCP_RESOURCE_SERVER_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`, and `CORS_ORIGINS` to include your deployed hostname and allowed client origins.
