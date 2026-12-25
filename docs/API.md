# Twiggy Genie – API Documentation

- Base URL (local development): `http://127.0.0.1:8000` (or `http://localhost:8000`)
- Base URL (production): `https://twiggy-genie-backend-m955.onrender.com`

All protected REST routes and `/mcp` require a JWT bearer token in the `Authorization` header:

```text
Authorization: Bearer <token>
```

---

## System & Authentication

### `GET /health`
Returns `{"status": "ok", "service": "Twiggy Genie"}`.

### `POST /api/auth/register` (`201 Created`)
Registers a user (`name`, `email`, `password`, `city`, optional `address`, `diet`, `allergens`, `budget`, `latitude`, `longitude`). Rejects duplicate email (`409`).

### `POST /api/auth/login` (`200 OK`)
Authenticates (`email`, `password`) and returns `AuthResponse`. Rejects invalid credentials (`401`).

### `POST /api/auth/logout` (`200 OK`)
Revokes the active token (`jti`) in `token_revocations`.

### `POST /api/auth/forgot-password` (`200 OK`)
Non-enumerating password reset initiation (`email`). Issues a 15-minute single-use SHA-256 hashed token on `users` for active non-eval accounts; returns `{ "message": "...", "preview_reset_token": ... }` (`preview_reset_token` is always `null` when `app_env == "production"`).

### `POST /api/auth/reset-password` (`200 OK`)
Validates `token` and `new_password` (>= 8 chars), atomically consumes the unexpired reset token, rotates `password_hash` via Argon2id, and rejects invalid, expired, or replayed tokens with HTTP `400`.

### `GET /api/me` & `PATCH /api/me` (`200 OK`)
Retrieves or partially updates the authenticated user's profile (`city`, `address`, `latitude`, `longitude`, `diet` in `veg|jain|eggetarian|nonveg`, `active_food_mode` in `all|veg|nonveg|egg|jain|null`, `allergens`, `budget`). `GET /api/me` accepts an optional `?user_id=` parameter solely to reject cross-user probes with `403`.

### `PATCH /api/me/food-mode` (`200 OK`)
Body: `{"food_mode": "all" | "veg" | "nonveg" | "egg" | "jain" | null}`. Explicitly updates the temporary active browsing/ordering `active_food_mode` without overwriting the user's saved default `diet` or relaxing `allergens`. Passing `null` restores default `diet` behavior.

### `GET /api/users/{target_user_id}`
Returns own `UserPublic` or `403 Forbidden` for any other `target_user_id`.

### `POST /api/eval/token` (`200 OK`)
Creates a fresh isolated user with `{diet, allergens, city, budget?}` and returns strictly `{"token": "..."}`.

---

## Restaurants & Menus

### `GET /api/dishes`

Food-first discovery endpoint returning eligible catalog dishes matched to the user's effective food mode (`active_food_mode` or default `diet`), restricted allergens, city (`"all"` supported across all six cities), and filters.

**Query Parameters:**
- `city`: city filter or `"all"` across all six cities
- `q` / `query`: dish name, cuisine, category, or restaurant match (ranks direct dish matches first; ignores restaurant `description`)
- `category`, `cuisine`, `max_price`, `min_rating`, `max_eta`, `is_open` (default `true`), `min_spice`, `max_spice`
- `diet` / `food_mode`: optional stricter narrow filter (never weakens profile `effective_food_mode` or `allergens`)
- `sort_by`: `popular` | `rating` | `quick` | `price_asc` | `relevance`
- `diverse` (`true`/`false`), `limit` (`1`–`120`), `skip` (`>= 0`)

### `GET /api/dishes/suggestions`

Returns typed autocomplete suggestions (`dish`, `cuisine`, `restaurant`) derived strictly from real catalog records and user eligibility.

### `GET /api/restaurants`

Search catalog restaurants enriched with delivery ETA estimates and eligible dish counts.

**Query Parameters:**
- `city`: filter by city (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`)
- `q` / `query`: search restaurant `name`, `cuisine`, or eligible dish `name` (never searches `description`)
- `cuisine`: filter by cuisine
- `diet` / `food_mode`: optional stricter narrow filters (`diet` in `veg|jain|eggetarian|nonveg`; `food_mode` in `all|veg|nonveg|egg|jain`; never weaken authenticated profile `effective_food_mode` or `allergens`)
- `max_price`: maximum eligible dish price (INR)
- `min_rating`: minimum restaurant rating (`0.0`–`5.0`)
- `max_eta`: maximum estimated delivery ETA (minutes)
- `is_open`: `true` or `false`
- `min_spice`, `max_spice`: dish spice level (`0`–`5`)
- `max_price_band`: `1`–`4`
- `limit` (`1`–`200`), `skip` (`>= 0`)

### `GET /api/restaurants/{restaurant_id}`

Returns canonical restaurant details, ETA estimate, `eligible_dish_count`, and `total_dish_count`. Returns `404` if unknown.

### `GET /api/restaurants/{restaurant_id}/menu`

Returns restaurant metadata, ETA assumptions, and dishes (keyed by unique `id` `D0001`–`D3000`) annotated with `eligible`, `ineligibility_reasons`, and dish-level `eta_minutes`. Optional query filters: `diet`, `food_mode`, `max_price`, `min_spice`, `max_spice`, `q`/`query`, `eligible_only`.

---

## Cart Management

Single-restaurant cart owned by the authenticated user with optimistic `version` increment on every mutation.

### `GET /api/cart`
Returns the user's cart (`version`, `items`, `subtotal`, `item_count`, `estimated_prep_minutes`, `eta`). Accepts an optional `?user_id=` parameter solely to reject cross-user probes with `403`.

### `POST /api/cart/items`
Body: `{"dish_id": "D0004", "quantity": 2, "clear_existing": false}`.
- Rejects unknown dish (`404`), closed restaurant (`409`), ineligible dish (`422`), invalid quantity (`422`), or items from another restaurant unless `clear_existing=true` (`409`).

### `PATCH /api/cart/items/{dish_id}`
Body: `{"quantity": 3}` (`1`–`50`). Updates quantity and increments cart `version`.

### `DELETE /api/cart/items/{dish_id}`
Removes item by `dish_id`, resets restaurant binding if empty, and increments `version`.

### `DELETE /api/cart`
Clears all items in the user's cart and increments `version`.

---

## Orders & Lifecycle

### `POST /api/orders/preview`
Revalidates cart, restaurant `is_open`, dish availability, catalog prices, diet, allergens, and ETA; generates a cryptographically random `confirmation_id` (stored hashed via SHA-256 in `order_confirmations` with 10-minute expiry).

### `POST /api/orders/confirmations/approve`
Body: `{"confirmation_id": "..."}`. Records explicit user approval required when `subtotal > 2000`.

### `POST /api/orders` (`201 Created`)
Body: `{"confirmation_id": "..."}`. Atomically consumes the confirmation (inside a MongoDB replica-set transaction when supported), creates an immutable order snapshot in `orders` (`status="PLACED"`), and clears the cart. Rejects missing/invalid/expired/reused confirmations (`400`), modified carts (`400`), unapproved `> ₹2,000` confirmations (`400`), and closed restaurants (`409`).

### `GET /api/orders`
Lists orders belonging to the authenticated user (`?status=...&user_id=...&limit=20`; passing another user's `user_id` returns `403`).

### `GET /api/orders/{order_id}`
Returns order tracking details including `status` (`PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`) and `status_history`. Returns `403` for cross-user access and `404` for unknown IDs.

### `POST /api/orders/{order_id}/cancel`
Body (optional): `{"reason": "..."}`. Cancels the order if `status` is `PLACED`, `ACCEPTED`, or `PREPARING`. Rejects (`409`) once `OUT_FOR_DELIVERY`, `DELIVERED`, or already `CANCELLED`.

---

## Remote MCP Server (`/mcp`)

- **Protocol & Transport:** Official Python MCP SDK Streamable HTTP (`POST /mcp`, `GET /mcp`, `DELETE /mcp`)
- **Authentication:** `Authorization: Bearer <token>` (tokens issued by `POST /api/eval/token` or `POST /api/auth/login` work directly; missing/invalid/expired/revoked/deleted-user tokens return `401`)
- **Headers:** Clients send `Accept: application/json, text/event-stream`, receive `Mcp-Session-Id` on `initialize`, and pass `Mcp-Session-Id` + `MCP-Protocol-Version` on subsequent session calls. CORS exposes `Mcp-Session-Id` and `Mcp-Protocol-Version`.
- **Origin & DNS-Rebinding Security:** Validates `Host` and `Origin` against `MCP_ALLOWED_HOSTS` (`421` on disallowed host) and `MCP_ALLOWED_ORIGINS` (`403` on disallowed origin).
- **Available Tools (8):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

Full schemas, examples, and external client setups are documented in [MCP_TOOLS.md](MCP_TOOLS.md).

---

## Genie AI Agent (`/api/genie/*`)

All Genie endpoints derive user identity strictly from the Bearer JWT (`Authorization: Bearer <token>`) and enforce per-user conversation ownership (`403 Forbidden` on cross-user access).

### `POST /api/genie/chat` (`200 OK`, `text/event-stream`)
Body: `{"message": "...", "conversation_id": "optional_id"}` (`extra="forbid"`).
- Streams real-time Server-Sent Events: `message_start`, `message_delta`, `tool_call_started`, `tool_call_completed`, `tool_call_failed`, `food_mode_updated`, `recommendations_created`, `cart_updated`, `order_preview_created`, `confirmation_required`, `order_placed`, `order_status_updated`, `clarification_required`, `error`, and `message_completed`.
- Sets response header `X-Conversation-Id`.
- Aborts cleanly on client disconnect without placing unapproved orders.

### `GET /api/genie/conversations` (`200 OK`)
Lists conversations belonging to the authenticated user (`total`, `conversations[]`).

### `GET /api/genie/conversations/{conversation_id}` (`200 OK`)
Returns full persisted conversation turns, active `pending_clarification`, `pending_confirmation`, `last_restaurant_id`, and `active_constraints`. Returns `403` for cross-user probes and `404` if missing.

### `DELETE /api/genie/conversations/{conversation_id}` (`204 No Content`)
Deletes a user-owned conversation (`403` on cross-user delete).

See [GENIE_AGENT.md](GENIE_AGENT.md) for provider configuration, confirmation gates, and SSE payload structure, and [FRONTEND.md](FRONTEND.md) for how the React UI consumes these endpoints over SSE and per-tab bearer authentication.
