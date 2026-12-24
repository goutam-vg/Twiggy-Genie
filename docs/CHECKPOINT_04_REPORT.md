# Checkpoint 04 Report – Twiggy Commerce Backend

**Project:** Twiggy Genie (`Twiggy-Genie/`)  
**Checkpoint:** 04 – Catalog Search, Menu Retrieval, ETA Service, Diet/Allergen Eligibility, Cart, Orders & Lifecycle Simulator  
**Status:** PASSED (ALL 25 OFFLINE TESTS & ALL 5 LIVE MONGODB ATLAS TESTS PASSING)

---

## 1. Implemented Service & API Architecture

All domain logic lives in reusable services under `backend/app/services/`, leaving FastAPI routers thin and preserving future MCP tool parity:

| Service | Module | Responsibility |
| --- | --- | --- |
| `ETAService` | [`eta_service.py`](../backend/app/services/eta_service.py) | Haversine distance (`6371.0 km`), configurable speed (`25.0 km/h`), `prep_minutes + travel_minutes`, deterministic city-centre fallback with `is_estimate` & assumption disclosure |
| `EligibilityService` | [`eligibility_service.py`](../backend/app/services/eligibility_service.py) | Enforces `veg`, `jain` (`jain_friendly=true`), `eggetarian`, `nonveg`, allergen normalization/aliases, conservative rejection of missing/ambiguous allergens |
| `RestaurantService` | [`restaurant_service.py`](../backend/app/services/restaurant_service.py) | Retrieves canonical restaurant details by unique `restaurant_id` (`R001`–`R120`) with ETA & dish counts |
| `MenuService` | [`menu_service.py`](../backend/app/services/menu_service.py) | Retrieves restaurant menu keyed by unique `dish_id` (`D0001`–`D3000`), annotating `eligible`, `ineligibility_reasons`, and dish-level `eta_minutes` |
| `RestaurantSearchService` | [`restaurant_search_service.py`](../backend/app/services/restaurant_search_service.py) | Filters by `city`, `cuisine`, `q`/`query` (excluding `description`), `diet`, `max_price`, `min_rating`, `max_eta`, `is_open`, `min_spice`/`max_spice`, `max_price_band` |
| `CartService` | [`cart_service.py`](../backend/app/services/cart_service.py) | Single-restaurant cart binding, server-calculated totals, optimistic `version` increment, strict `dish_id` lookup, `is_open` & eligibility checks |
| `OrderService` | [`order_service.py`](../backend/app/services/order_service.py) | Checkout revalidation, SHA-256 hashed confirmations, `> ₹2,000` explicit approval, atomic Atlas transaction placement, immutable snapshots, ownership & cancellation policy |
| `OrderSimulatorService` | [`order_simulator_service.py`](../backend/app/services/order_simulator_service.py) | Deterministic atomic transitions (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`), duplicate-transition protection, batch `advance_due_orders()` |

### REST Endpoints Implemented
- `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/menu` ([`routes_restaurants.py`](../backend/app/api/routes_restaurants.py))
- `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart` ([`routes_cart.py`](../backend/app/api/routes_cart.py))
- `POST /api/orders/preview`, `POST /api/orders/confirmations/approve`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel` ([`routes_orders.py`](../backend/app/api/routes_orders.py))
- Reproducible Simulator CLI: [`backend/scripts/simulate_orders.py`](../backend/scripts/simulate_orders.py)

---

## 2. Policies Documented

1. **Cross-Restaurant Cart Policy:** Adding a dish from a second restaurant while items exist in the cart returns `409 Conflict` unless `clear_existing=true` is explicitly passed; existing items are never silently discarded.
2. **Closed Restaurant Availability Policy:** All 9 closed restaurants (`R013, R026, R039, R052, R065, R078, R091, R104, R117`) are rejected both on `add_to_cart` and authoritatively during `preview_order` / `place_order` even if items were already in the cart when the restaurant closed.
3. **Order Cancellation Policy:** Cancellation is permitted in `PLACED`, `ACCEPTED`, and `PREPARING`, and rejected (`409 Conflict`) once `OUT_FOR_DELIVERY`, `DELIVERED`, or already `CANCELLED`.
4. **ETA Assumptions:** Uses `prep_minutes + ceil((haversine_km / 25.0) * 60)` when exact delivery coordinates exist (`is_estimate=false`), and falls back deterministically to the city centre (`is_estimate=true`) when coordinates are absent (such as `/api/eval/token` profiles).

---

## 3. Actual Execution & Test Results

| Command | Scope | Result |
| --- | --- | --- |
| `python scripts/simulate_orders.py --help` | CLI simulator interface verification | **PASSED** (Exit `0`) |
| `pytest -v -rs -m "not live_db"` | All 32 commerce test scenarios (search, menu, ETA, cart, 9 closed restaurants, orders, snapshots, simulator, cancellation, isolation) + Checkpoints 02–03 regression | **25 passed, 5 deselected** (`151.26s`) |
| `pytest -v -rs -m live_db` | Live MongoDB Atlas commerce workflow (search, menu, `R013` closed rejection, peanut allergen rejection, `D0004` cart add, preview, transaction placement, cross-user `403`, simulator transition, cancel) + Checkpoints 02–03 live tests | **5 passed, 25 deselected** (`52.41s`) |

---

## 4. Acceptance Criteria Verification

| Acceptance Criterion | Status |
| --- | --- |
| Restaurant search & all filters work (city, cuisine, rating, price, diet, ETA, availability, spice) | **PASSED** |
| Menu retrieval works with unique dish IDs & full fields | **PASSED** |
| ETA calculations & deterministic city-centre fallback work | **PASSED** |
| Cart operations, server totals, versioning & ownership enforced | **PASSED** |
| Dish diet/allergen restrictions enforced conservatively | **PASSED** |
| Closed restaurants (all 9) rejected at cart & checkout | **PASSED** |
| Order creation, snapshots, lifecycle, cancellation & simulator work | **PASSED** |
| Offline & live Atlas tests + prior checkpoint regressions pass (`25` + `5` = `30` tests) | **PASSED** |

---

## 5. Remaining Limitations (Planned for Checkpoints 05–07)

- MCP Server (`/mcp` with 8 tools), Genie AI Agent (SSE streaming & LLM tool calling), and React Frontend are intentionally deferred to Checkpoints 05–07.
- Dedicated adversarial prompt-injection audit across all 8 injection restaurants (`R007, R023, R041, R058, R077, R096, R111, R118`) with Genie/MCP runs in Checkpoint 05+.
