# Twiggy Genie – React Frontend Architecture & Guide

## 1. Technology Stack & Tooling

- **Framework:** React 19, TypeScript 5.8 (`strict` mode via `tsc -b`)
- **Build Tooling:** Vite 7.3 (`@vitejs/plugin-react`), Tailwind CSS v4 (`@tailwindcss/vite`)
- **Routing & Icons:** `react-router-dom` v7, `lucide-react`
- **E2E Verification:** Playwright (`@playwright/test` Chromium)

---

## 2. Routing & Pages (`frontend/src/pages/`)

| Route | Component | Auth | Functionality |
| --- | --- | --- | --- |
| `/login` | `LoginPage` | Public-only | Redesigned 50/50 split-screen login (`AuthSplitLayout` + editorial tabletop food hero), password toggle, `Forgot password?` link, `POST /api/auth/login`, friendly error alerts |
| `/forgot-password` | `ForgotPasswordPage` | Public-only | Email input (`POST /api/auth/forgot-password`), non-enumerating confirmation state, non-prod verified reset continuation |
| `/reset-password` | `ResetPasswordPage` | Public-only | Token + new/confirm password (`POST /api/auth/reset-password`), visibility toggles, completion link back to `/login` |
| `/register` | `RegisterPage` | Public-only | Full signup (`POST /api/auth/register`) with city, address, `diet` (`veg`/`jain`/`eggetarian`/`nonveg`), allergen toggles, and default budget |
| `/` | `HomePage` | Protected | Food-first discovery canvas: warm greeting, sticky `FoodSearchBar`, synchronized `FoodModeSelector` (`All`/`Veg`/`Non-Veg`/`Egg`/`Jain`), scrollable `FOOD_CATEGORIES`, `"Popular dishes near you"`, `"Trending near you"`, `"Quick bites"`, `"Your favourites"`, secondary `"Explore restaurants"`, and warm `"Ask Genie"` card |
| `/explore` | `ExplorePage` | Protected | Unified dish & restaurant discovery (`GET /api/dishes` + `GET /api/restaurants`) with `FoodSearchBar`, `FoodModeSelector`, city (`All Cities` + 6 cities), cuisine, max price, min rating, max ETA, spice level (`0`–`5`), open-only filters, direct `+ Add` dish actions, and `MenuListModal` |
| `/genie` | `GeniePage` | Protected | Responsive 3-pane workspace: `ConversationHistory` (left), `ChatWindow` SSE stream + `OrderPreviewPanel` (center), and `CartPanel` (right); collapsible mobile drawers (`< lg`) |
| `/orders` | `OrdersPage` | Protected | Order lifecycle progress bar (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`), status history timestamps, `Track via Genie` (invokes Genie + MCP `track_order`), and eligible `Cancel Order` (`POST /api/orders/{id}/cancel`) |
| `/profile` | `ProfilePage` | Protected | Edits city, address, diet, allergens, and default budget (`PATCH /api/me`), then refreshes `/api/cart` and invalidates stale order previews |

---

## 3. Component & Context Structure (`frontend/src/`)

```text
frontend/src/
├── components/
│   ├── cart/          CartPanel.tsx, CartItem.tsx, ReplaceCartConfirmModal.tsx
│   ├── chat/          ChatWindow.tsx, DishRecommendationCards.tsx, MessageBubble.tsx,
│   │                  MessageInput.tsx, ConversationHistory.tsx, OrderPreview.tsx, HighValueApprovalDialog.tsx
│   ├── discovery/     DishCard.tsx, FoodModeSelector.tsx, FoodSearchBar.tsx
│   ├── layout/        AuthSplitLayout.tsx, AppLayout.tsx, Navbar.tsx
│   ├── orders/        OrderTracker.tsx
│   ├── profile/       ProfileForm.tsx
│   ├── restaurants/   RestaurantCard.tsx, RestaurantGrid.tsx, MenuList.tsx
│   ├── tool-trace/    ToolTrace.tsx (GenieActivity)
│   └── ui/            Badge.tsx, ErrorBoundary.tsx
├── context/
│   ├── AuthContext.tsx
│   ├── FoodDiscoveryContext.tsx
│   └── GenieContext.tsx
├── hooks/
│   └── useDebouncedValue.ts
├── pages/             LoginPage.tsx, RegisterPage.tsx, HomePage.tsx, ExplorePage.tsx,
│                      GeniePage.tsx, OrdersPage.tsx, ProfilePage.tsx
├── services/
│   ├── api.ts         Typed REST client (auth, profile/food-mode, dishes, catalog, cart read, high-value approve, orders, conversations)
│   ├── foodImages.ts  Local 20-image food photography asset mapper & category metadata
│   └── sse.ts         Incremental fetch ReadableStream SSE parser
├── types/api.ts
└── utils/format.ts
```

---

## 4. Authentication & Session Security (`AuthContext.tsx`)

- **Per-Tab Session Storage (`twiggy_genie_session_v1`):** Stores short-lived JWT metadata (`{token, expiresAtMs}`) in `window.sessionStorage` and React state — **never `localStorage`**, avoiding persistent cross-session credential leakage in the browser.
- **Architectural Trade-off:** Because the existing FastAPI backend uses `HTTPBearer` (`Authorization: Bearer <token>`) without HttpOnly cookie middleware (preserving `/api/eval/token` compatibility), bearer tokens are transmitted via `Authorization` headers and kept scoped to the active browser tab.
- **Expiration & Revocation Handling:** A client-side timer clears expired sessions automatically, `Logout` invokes `POST /api/auth/logout` (revoking `jti` in `token_revocations`), and any `401 Unauthorized` response immediately resets auth + Genie workspace state and redirects to `/login`.

---

## 5. SSE Streaming & Genuine MCP Tool Traces (`services/sse.ts`, `ToolTrace.tsx`)

- `streamGenieChat()` reads `POST /api/genie/chat` via `fetch` `ReadableStream` + streaming `TextDecoder`, buffering across arbitrary TCP chunk boundaries and splitting events on `\r?\n\r?\n`.
- Parses and handles all 15 backend `AgentEventType` events:
  `message_start`, `message_delta`, `tool_call_started`, `tool_call_completed`, `tool_call_failed`, `food_mode_updated`, `recommendations_created`, `cart_updated`, `order_preview_created`, `confirmation_required`, `order_placed`, `order_status_updated`, `clarification_required`, `error`, and `message_completed`.
- `GenieActivity` (`ToolTrace.tsx`) renders clean, consumer-friendly progress steps (`"Finding nearby kitchens..."`, `"Checking live menu..."`) derived solely from backend SSE payloads and redacts raw JSON, JWTs, database IDs, internal tool names, delivery addresses, and confirmation tokens.
- `DishRecommendationCards` renders inline clickable food cards emitted by `recommendations_created` events inside `MessageBubble.tsx`.

---

## 6. Authoritative Cart, Preview & `> ₹2,000` Approval Flow

- **No Frontend Bypass:** `services/api.ts` intentionally omits direct cart mutation (`POST/PATCH/DELETE /api/cart/*`) and `POST /api/orders` client calls. Adding dishes from Explore/Menu (`Add via Genie`), incrementing/decrementing item quantities (`+`/`-`), removing items, confirming previews, and cancelling previews all invoke `sendMessage(...)` through `POST /api/genie/chat` -> `/mcp`.
- **Order Preview & Explicit Confirmation:** `OrderPreviewPanel` renders restaurant, itemized quantities, prices, subtotal, ETA, expiry timestamp, and verified diet/allergen badges. If the cart changes (`cart_updated` with modified version) or user restrictions change (`ProfileForm`), any previous confirmation state is cleared immediately.
- **Orders Above ₹2,000 (`HighValueApprovalDialog.tsx`):** When `requires_high_value_approval` is `true`, `"Confirm & Place Order"` remains hidden/locked until the user opens the approval modal and deliberately clicks `"Grant High-Value Approval"`, posting `POST /api/orders/confirmations/approve` with the user's Bearer JWT before allowing explicit order placement via Genie + MCP.

---

## 7. Responsive Layout & Error Handling

- **Responsive Breakpoints:** Desktop (`lg+`) shows 3 panes (`Conversations | Chat | Live Cart`). Mobile/tablet viewports (`390x844` tested with zero horizontal overflow) collapse `Navbar` links and provide `History` and `Cart (N)` modal drawers in `GeniePage`.
- **Error Boundaries & Recoverable States:** React top-level `ErrorBoundary`, `AbortController` debounced search cleanup, SSE retry UI (`Retry` + abort control on stream failure), empty/ineligible dish states, and clear inline validation banners.

---

## 8. Running & Testing the Frontend

```powershell
cd Twiggy-Genie\frontend
npm install
npm run build         # Type-check (tsc -b) + production Vite bundle
npm run dev           # Starts http://127.0.0.1:5173 (connects to matching loopback :8000 backend when VITE_API_BASE_URL is unset)

# End-to-End Playwright verification (Chromium against seeded FastAPI + /mcp + DeterministicTestProvider)
npx playwright test --reporter=list
```
