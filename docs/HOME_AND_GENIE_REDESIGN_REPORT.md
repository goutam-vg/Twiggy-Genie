# Twiggy Genie – Food-First Homepage & Consumer Genie Redesign Report

## 1. Executive Summary

Twiggy Genie's web application and Genie orchestration layer were redesigned from a technical, restaurant-first prototype into a consumer-friendly, food-first discovery and conversational ordering platform inspired by modern food-delivery interfaces (`#FFF8F0` warm cream background, `#FFFFFF` cards, `#F47745` / `#E96A32` coral-orange accents, `#252525` ink) while keeping **100% of existing Checkpoints 01–08 backend architecture, MongoDB Atlas data, `/mcp` Streamable HTTP tooling, confirmation security, and allergen guardrails intact**.

Every verified post-redesign test suite passed cleanly:
- **Backend Offline Regression Suite:** `74 passed, 11 deselected` (`test_food_mode_and_dish_discovery.py` + Checkpoints 01–07)
- **Live MongoDB Atlas Suite (`-m live_db`):** `10 passed, 75 deselected`
- **40-Intent AccioJob Official Benchmark (Live Atlas, `deterministic` CI provider):** `40/40 (100.0%)` passed with `0` dietary, `0` allergen, `0` budget, `0` confirmation, and `0` prompt-injection failures
- **Frontend TypeScript Check (`npx tsc --noEmit`) & Vite Build (`npm run build`):** `0` errors (`✓ 1816 modules transformed`, built in `18.91s`)
- **Playwright Chromium End-to-End Suite (`5/5` specs):** Passed (`1.9m`, exit `0`) across desktop (`1280×800`) and mobile (`390×844`) viewports

---

## 2. Issues Identified in Prior Screens & Fixed Design Goals

| Area | Prior Screen Issues | Redesigned Solution |
| --- | --- | --- |
| **Homepage Hero & Hierarchy** | Dark technical banner (`"Powered by MCP & Authoritative Guardrails"`) above text-only restaurant cards (`R001`, `R031`, `R073`). | Removed dark technical hero completely; elevated sticky search bar, Veg/Non-Veg food-mode selector, food categories, and food-photo dish cards (`"Popular dishes near you"`, `"Trending near you"`, `"Quick bites"`, `"Your favourites"`). Restaurants appear secondary below dishes under `"Explore restaurants"`. |
| **Food vs. Restaurant Discovery** | Homepage queried restaurants only; dish names, dish photos, and add actions required clicking into a restaurant modal. | Added real dish discovery service (`GET /api/dishes`, `GET /api/dishes/suggestions`) ranking matching dishes above cuisine/restaurant matches with 4:3 photography, spice/ETA badges, ratings, and direct `+ Add` / stepper controls. |
| **Static Preference Lock** | Signup `diet` permanently locked discovery unless the user mutated their permanent profile setting. | Separated saved default `profile.diet` from deliberate temporary `profile.active_food_mode` (`all`, `veg`, `nonveg`, `egg`, `jain`) updated via `PATCH /api/me/food-mode` or explicit user confirmation in Genie. Allergens remain strictly enforced across every mode. |
| **Genie Customer Experience** | Header showed `Connected to Twiggy MCP (/mcp) • Conv conv_...`; activity showed `MCP Agent Activity`, `search_restaurants • 1087ms`, `R001`, `D0011`, and `Live Cart v2`. | Sanitized customer UI via `describeToolStart`, `sanitizeActivitySummary`, and `ToolTrace.tsx` (`GenieActivity`); removed raw IDs (`R001`, `D0011`), cart versions, latencies, and `MCP` strings from customer views while keeping genuine MCP execution intact underneath. |
| **Chat Ordering Ergonomics** | Genie responses returned text lists only. | Added `RECOMMENDATIONS_CREATED` SSE events & `DishRecommendationCards` rendering clickable dish cards with real 4:3 photos, ratings, ETA, prices, and one-click `Add` buttons inside chat bubbles. |

---

## 3. Food-First Homepage & Global Discovery Implementation

### A. Backend Catalog & Food-Mode Separation
- **Food Mode Schema (`backend/app/models/user.py`, `backend/app/schemas/user.py`):** Added `FoodMode` (`all`, `veg`, `nonveg`, `egg`, `jain`) and nullable `UserProfile.active_food_mode` (`default=None`), plus `FoodModeUpdateRequest`.
- **Preserved Saved Diet + Strict Allergen Safety (`backend/app/services/eligibility_service.py`):**
  - `effective_food_mode(profile)` returns `profile.active_food_mode` when explicitly toggled by the user, or falls back to `diet_to_food_mode(profile.diet)` when unset.
  - External `/mcp` clients and query params (`?diet=...`, `?food_mode=...`) can only **narrow** strictness and never weaken the user's effective food mode or bypass `profile.allergens`.
  - Allergens (`peanut`, `dairy`, `soy`, `egg`, `shellfish`, `gluten`, `tree_nut`, plus missing/ambiguous allergen flags) remain rejected unconditionally in `all`, `veg`, `nonveg`, `egg`, and `jain` modes.
- **Dish Discovery & Autocomplete (`backend/app/services/dish_discovery_service.py`, `backend/app/api/routes_dishes.py`):**
  - `GET /api/dishes`: Returns eligible dishes across `popularity`, `rating`, `quick`, `price_asc`, and `relevance` sorts, supporting `city` (`all` or city name), `q`/`query`, `category`, `cuisine`, `max_price`, `min_rating`, `max_eta`, `min_spice`, `max_spice`, `is_open`, and visual `diverse` deduplication (`tier_unique_visual`).
  - `GET /api/dishes/suggestions`: Autocomplete across live dishes, cuisines, and open restaurants (never trusting restaurant `description` text).
- **Explicit Food Mode Endpoint (`backend/app/api/routes_profile.py`, `backend/app/services/auth_service.py`):** Added `PATCH /api/me/food-mode` (`AuthService.set_food_mode`) to toggle `active_food_mode` without overwriting `profile.diet`.

### B. Frontend Discovery & Local Photography Assets
- **20 Local 640×480 Dish Assets (`frontend/src/assets/dishes/`, `frontend/src/services/foodImages.ts`, `backend/app/core/dish_images.py`):**
  - Covers all dataset dish types (`biryani_veg_paneer`, `biryani_meat`, `masala_dosa`, `idli_vada_sambar`, `paneer_butter_masala`, `butter_chicken_rogan`, `dal_makhani_rice`, `chole_bhature_paratha`, `hakka_noodles`, `fried_rice`, `chilli_paneer_manchurian`, `street_chaat_puri`, `pav_bhaji_vada_pav`, `kathi_roll`, `chettinad_chicken`, `seafood_prawn_fish`, `coastal_thali`, `healthy_salad_bowl`, `gulab_jamun_rasmalai`, `chocolate_brownie_custard`).
- **Synchronized Discovery Components (`frontend/src/context/FoodDiscoveryContext.tsx`, `frontend/src/components/discovery/`):**
  - `FoodModeSelector.tsx`: Unified pill selector (`All`, `Veg`, `Non-Veg`, `Egg`, `Jain`) shared across Home, Explore, and Genie, plus a one-click reset pill back to the user's saved default preference when temporarily overridden.
  - `FoodSearchBar.tsx`: Sticky debounced search (`220ms`) with live API suggestions, recent session searches, clear button, and popular chips.
  - `DishCard.tsx`: Photo-led dish cards showing 4:3 photography, Veg/Non-Veg/Jain indicator, spice icon, star rating, ETA badge, secondary restaurant & cuisine line, price in INR, and instant `+ Add` / `- qty +` actions routed strictly through Genie + MCP (`ReplaceCartConfirmModal.tsx` prompts before replacing a cart from another restaurant).

---

## 4. Consumer-Friendly Genie AI & Recommendation Cards

- **Authenticated Mode-Switch Client (`backend/app/agent/food_mode_client.py`):** Executes `PATCH /api/me/food-mode` over HTTP with the user's Bearer JWT without importing commerce services directly in `app/agent/`.
- **Smart Polite Switch & Clarification (`backend/app/agent/nlu.py`, `backend/app/agent/orchestrator.py`):**
  - If a Vegetarian/Jain user asks for a non-veg dish (e.g., chicken biryani) without having toggled Non-Veg yet, Genie stores `pending_mode_switch` on `ConversationDocument` and asks: *"Would you like to switch to Non-Veg for this order?"*
  - Upon explicit confirmation (`"Yes"` / `"Go ahead"`), Genie updates `/api/me/food-mode`, replays the request through MCP tools, and continues seamlessly. If `Non-Veg` or `All` is already active, Genie searches immediately without nagging.
  - Allergen conflicts never offer a switch and are rejected with safe explanation.
- **Visual Dish Recommendations (`RECOMMENDATIONS_CREATED` SSE event, `DishRecommendationCards.tsx`):**
  - Extracts top eligible dishes returned from real MCP `get_menu` responses into structured recommendation cards rendered directly inside `MessageBubble.tsx` with clickable `Add` buttons.
- **Clean Consumer Copy (`ToolTrace.tsx`, `utils/format.ts`, `CartPanel.tsx`, `OrderPreview.tsx`):**
  - Replaced raw IDs, tool identifiers, latencies, cart versions, and `MCP` jargon in UI strings with plain-English consumer labels (`"Finding nearby kitchens..."`, `"Checking live menu..."`, `"Adding dish to your bag..."`, `"Selection: Non-Veg"`, `"Your Cart"`).

---

## 5. Verification & Test Results

| Verification Check | Command | Observed Result |
| --- | --- | --- |
| **Offline Backend Regression** | `cd backend; ..\.venv\Scripts\pytest.exe -v -rs -m "not live_db and not live_llm"` | **`74 passed, 11 deselected`** (`21m41s`, exit `0`; includes `test_food_mode_and_dish_discovery.py` `3/3` and Checkpoints 01–07) |
| **Live MongoDB Atlas Suite** | `cd backend; ..\.venv\Scripts\pytest.exe -v -rs -m live_db` | **`10 passed, 75 deselected`** (`2m02s`, exit `0`; Atlas seeding, auth, commerce, Genie, `/mcp`, and replay security) |
| **40-Intent Official Benchmark** | `.\.venv\Scripts\python.exe evaluations\run_evaluations.py --db atlas --provider deterministic` | **`40/40 passed (100.0%)`** on live Atlas; **`0` violations** across diet, allergen, budget, confirmation, and prompt injection (`144` tool calls, `3.6` avg/intent, `6194.22 ms` avg latency, `16,001` tokens; temp eval data cleaned up) |
| **TypeScript Typecheck** | `cd frontend; npx tsc --noEmit` | **Exit `0`** (zero errors) |
| **Frontend Production Build** | `cd frontend; npm run build` | **`✓ 1816 modules transformed`, built in `18.91s`** (all 20 local dish assets + login hero bundled cleanly) |
| **Playwright Chromium E2E** | `npx playwright test` (with `PW_REUSE_SERVER=1`, explicit backend `8010` + frontend `5173` lifecycle) | **`5/5 passed` (`1.9m`, exit `0`)** covering auth, login redesign, food-first discovery, mode toggle sync, Genie cards, preview, `> ₹2,000` approval, tracking, cancellation, and mobile responsiveness |

---

## 6. Screenshot Verification Inventory (`frontend/test-results/screenshots/`)

- [01_home.png](../frontend/test-results/screenshots/01_home.png) & [12_home_food_first_desktop.png](../frontend/test-results/screenshots/12_home_food_first_desktop.png) — Desktop food-first homepage (`What can I eat today?`, search bar, Veg/Non-Veg pills, categories, diverse dish grid above restaurants)
- [02_explore.png](../frontend/test-results/screenshots/02_explore.png) — Explore filters, dish results, and secondary open restaurants
- [13_genie_welcome.png](../frontend/test-results/screenshots/13_genie_welcome.png) — Clean consumer Genie welcome canvas with mode toggle and suggested prompts
- [03_genie_preview.png](../frontend/test-results/screenshots/03_genie_preview.png) & [14_genie_cards_preview.png](../frontend/test-results/screenshots/14_genie_cards_preview.png) — Genie conversation with clickable dish cards, sanitized step progress, live bag, and confirmation preview
- [04_orders.png](../frontend/test-results/screenshots/04_orders.png), [05_high_value_modal.png](../frontend/test-results/screenshots/05_high_value_modal.png), [06_profile.png](../frontend/test-results/screenshots/06_profile.png) — Orders tracking, `> ₹2,000` deliberate approval modal, and profile restrictions
- [07_mobile_cart.png](../frontend/test-results/screenshots/07_mobile_cart.png), [15_home_food_first_mobile.png](../frontend/test-results/screenshots/15_home_food_first_mobile.png), [16_genie_mobile.png](../frontend/test-results/screenshots/16_genie_mobile.png) — Mobile (`390×844`) responsive food grid, pill controls, sticky cart drawer, and mobile Genie view
- [08_login_desktop.png](../frontend/test-results/screenshots/08_login_desktop.png), [09_login_mobile.png](../frontend/test-results/screenshots/09_login_mobile.png), [10_forgot_confirmation.png](../frontend/test-results/screenshots/10_forgot_confirmation.png), [11_reset_success.png](../frontend/test-results/screenshots/11_reset_success.png) — Split-screen login & password reset flows verified alongside redesign

---

## 7. Notes & Remaining Scope

1. **Image Asset Sourcing:** 13 dish photographs were generated via Imagen (`image-generator`) and 7 categories (`gulab_jamun_rasmalai.jpg`, `chocolate_brownie_custard.jpg`, `seafood_prawn_fish.jpg`, `kathi_roll.jpg`, `healthy_salad_bowl.jpg`, `coastal_thali.jpg`, `chettinad_chicken.jpg`) were curated locally from Wikimedia Commons CC-licensed photography after hitting Imagen quota rate limiting; all 20 are bundled offline inside `frontend/src/assets/dishes/`.
2. **Evaluation Provider Scope:** Post-redesign Atlas evaluation ran all 40 official intents using `deterministic` (`40/40`, `100.0%`). The opt-in live Gemini evaluation (`evaluations/reports/live_gemini_summary.md`, `13/13`) was not re-run in this session to avoid unrequested paid API calls.
3. **Dataset City Distribution:** In the supplied official `twiggy_genie_v1` dataset, `Paneer Biryani` exists in Hyderabad, Chennai, Mumbai, Pune, and Delhi (not Bengaluru); searching `"Paneer Biryani"` while filtered to Bengaluru returns Bengaluru Paneer/Biryani options unless `All Cities` is selected.
4. **Windows Playwright Subprocess Teardown:** Running `npx playwright test` directly via Playwright's built-in `webServer` cleanup can hang on Windows child-process stdio handles; using `PW_REUSE_SERVER=1` with explicit server start/stop cleanly exits `0`.
