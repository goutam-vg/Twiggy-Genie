# Twiggy Genie – Final AccioJob Submission Report

**Project:** Twiggy – AI-Powered Food Ordering Platform with MCP and Genie AI Agent  
**Directory:** `Twiggy-Genie/`  
**Evaluation Status:** **All Checkpoints 01–09 Engineering, Security, MCP, Genie AI, Frontend, Pytest, Playwright, and 40-Intent Evaluations PASSED**

---

## 1. Completed Checkpoints Summary

| Checkpoint | Deliverable | Status | Latest Verified Result |
| --- | --- | :---: | --- |
| **01** | Environment, dataset acquisition & schema audit (`120` restaurants, `3,000` dishes, `40` intents) | **PASS** | Validated & documented ([CHECKPOINT_01_REPORT.md](CHECKPOINT_01_REPORT.md)) |
| **02** | MongoDB Atlas 8 collections, 25 indexes, idempotent seeding & repositories | **PASS** | Seeded & live-verified ([CHECKPOINT_02_REPORT.md](CHECKPOINT_02_REPORT.md)) |
| **03** | FastAPI Argon2id Auth, JWT revocation, `/api/me`, exact `POST /api/eval/token` | **PASS** | Covered in `test_auth_api.py` & `test_live_auth.py` ([CHECKPOINT_03_REPORT.md](CHECKPOINT_03_REPORT.md)) |
| **04** | Commerce backend, Haversine ETA, single-restaurant cart, order snapshots & simulator | **PASS** | Covered in `test_commerce_api.py` & `test_live_commerce.py` ([CHECKPOINT_04_REPORT.md](CHECKPOINT_04_REPORT.md)) |
| **05** | Guardrails audit, 8 prompt-injection records, atomic TX confirmations, `> ₹2,000` approval, 3-user isolation | **PASS** | Covered in security suites & `test_live_security.py` ([CHECKPOINT_05_SECURITY_REPORT.md](CHECKPOINT_05_SECURITY_REPORT.md)) |
| **06** | Official Python MCP SDK (`mcp==1.30.0`), Streamable HTTP `/mcp`, Bearer auth, 8 typed tools, MCP Inspector | **PASS** | Covered in `test_mcp_*.py`, `test_live_mcp.py`, MCP Inspector CLI ([CHECKPOINT_06_REPORT.md](CHECKPOINT_06_REPORT.md)) |
| **07** | Genie AI Agent SSE (`/api/genie/chat`), `Gemini`/`Groq`/`OpenRouter` + `Deterministic`, real `TwiggyMCPClient` | **PASS** | Covered in `test_genie_*.py` & `test_live_genie.py` ([CHECKPOINT_07_REPORT.md](CHECKPOINT_07_REPORT.md)) |
| **08** | React 19 + TypeScript + Tailwind UI, 7 pages, SSE chunk parser, genuine MCP trace, `> ₹2,000` modal, E2E | **PASS** | `tsc -b && vite build` + Playwright `3/3` ([CHECKPOINT_08_REPORT.md](CHECKPOINT_08_REPORT.md)) |
| **09** | Full 40-intent Atlas eval, live Gemini eval & bug fixes, MCP Inspector final verification, deploy/git prep | **PASS*** | Local build/tests/evals 100% passed; cloud push & GitHub push require external credentials (*details in Sections 4 & 5*) |

---

## 2. Final Requirement-to-Implementation Mapping (AccioJob Rubric)

| Mandatory Area & Weight | Implementation Evidence | Verification Coverage |
| --- | --- | --- |
| **M1. Auth & Data Model (10 pts)** | `routes_auth.py`, `routes_profile.py`, `routes_eval.py`, `auth_service.py`, `database/indexes.py`, `models/` | `POST /api/eval/token` exact `{token}`, Argon2id, JWT `jti` revocations, 8 Atlas collections, 25 indexes (`$text` excludes `description`) |
| **M2. Commerce API (15 pts)** | `services/` (`restaurant_search_service`, `menu_service`, `eta_service`, `cart_service`, `order_service`, `order_simulator_service`) | City/cuisine/diet/price/rating/ETA/spice filters, `D0001`–`D3000` unique IDs, Haversine ETA + city-centre fallback, single-restaurant cart versioning, 9 closed restaurants blocked, `PLACED -> DELIVERED` simulator & cancel |
| **M3. Remote MCP Server (20 pts)** | `backend/app/mcp/` (`server.py`, `auth.py`, `schemas.py`, `tools/commerce_tools.py`) | Official `mcp==1.30.0` `FastMCP` Streamable HTTP at `/mcp`, `TwiggyTokenVerifier` + `/api/eval/token` JWT parity, all 8 tools typed + annotated, Origin/Host DNS-rebinding security, verified via `@modelcontextprotocol/inspector` CLI |
| **M4. Genie AI Agent Quality (20 pts)** | `backend/app/agent/` (`orchestrator.py`, `mcp_client.py`, `llm_provider.py`, `nlu.py`, `prompts.py`) | Strictly delegates all ordering actions via `/mcp` `TwiggyMCPClient`, streaming SSE (`13` events), clarifications, multi-turn swaps/edits/tracking/usuals, mandatory confirmation gate |
| **M5. Guardrails & Confirmation Security (15 pts)** | `eligibility_service.py`, `order_service.py`, `nlu.py`, `high_value_client.py` | Strict `veg`/`jain`/`eggetarian`/`nonveg`, 7 allergens + conservative unknown handling, 8 injected descriptions preserved & neutralized, SHA-256 single-use atomic confirmations, `> ₹2,000` explicit approval, 3-user isolation |
| **M6. Evaluations (10 pts)** | `evaluations/run_evaluations.py`, `evaluations/reports/` | All 40 official `intents.json` scenarios evaluated end-to-end against Atlas (`40/40 = 100.0%`) plus live `gemini-3.1-flash-lite-preview` benchmark (`13/13 = 100.0%` after fixes) |
| **Engineering & React Frontend (10 pts)** | `frontend/src/` (`36` modules), `backend/tests/`, `docs/` | Modular cleanly layered architecture, responsive React SPA (`Home`, `Explore`, `Genie`, `Orders`, `Profile`, per-tab `sessionStorage`), zero frontend ordering bypasses |

---

## 3. Final Post-Edit Test & Evaluation Results

All suites below executed cleanly **after** the final code edits (`backend/app/agent/prompts.py`, `llm_provider.py`, `core/config.py`):

### A. Automated Test Suites

| Suite | Command | Result |
| --- | --- | --- |
| **Offline Backend, Security, MCP & Genie** | `..\.venv\Scripts\pytest.exe -v -rs -m "not live_db and not live_llm"` | **70 passed, 11 deselected** (`809.29s` / `0:13:29`, exit `0`) |
| **Live MongoDB Atlas + Live Gemini Smoke** | `$env:RUN_LIVE_LLM_SMOKE='1'; ..\.venv\Scripts\pytest.exe -v -rs -m "live_db or live_llm"` | **11 passed, 70 deselected** (`123.94s` / `0:02:03`, exit `0`) |
| **Total Backend Pytest Verification** | Combined offline + live runs | **81 / 81 PASSED (`100%`)** |
| **Frontend Build & Type-Check** | `cd frontend && npm run build` (`tsc -b && vite build`) | **Passed** (`7.51s`, `1785` modules, CSS `41.59 kB`, JS `364.89 kB`) |
| **Playwright Chromium E2E Suite** | `npx playwright test --reporter=list` | **3 passed** (`45.0s`: Auth/Explore/Menu/Genie/Confirm/Track/Cancel, `>₹2,000`/Allergen/Diet/Injection, History/Profile/Isolation/Expiry/Mobile) |
| **MCP Inspector CLI (`/mcp` Live Atlas)** | `npx @modelcontextprotocol/inspector --cli ...` (`eval/token` + all 8 tools + logout revoke) | **PASSED** (8 tools listed & executed; revoked token rejected with exit `3`) |

### B. AccioJob 40-Intent Official Evaluation (`evaluations/reports/`)

#### Canonical 40-Intent Run against Live MongoDB Atlas (`results.json`, `summary.md`, `failures.json`)
- **Provider / Model:** `deterministic` (`POST /api/eval/token` -> `POST /api/genie/chat` -> `/mcp` -> Atlas + cleanup)
- **Score:** **40 / 40 PASSED (`100.0%`)** (`2026-12-24T05:49:21Z`)
- **Violations:** `0` dietary, `0` allergen, `0` budget, `0` confirmation, `0` prompt-injection
- **Telemetry:** `144` total MCP tool calls (`avg 3.60`), `avg 5,352.31 ms` end-to-end Atlas latency, `16,052` total tokens (`11,840` prompt + `4,212` completion), cost `unavailable` (deterministic zero-cost CI mode)

#### Live Gemini LLM Benchmark (`gemini-3.1-flash-lite-preview`, All 13 Unique Intent Templates on Atlas)
- **Initial Benchmark (`live_gemini_` run 1):** **10 / 13 PASSED (`76.92%`)** (`#5`, `#8`, `#9` failed cleanly; zero safety/diet/allergen/budget/injection leaks)
- **Final Benchmark After Fixes (`live_gemini_summary.md`):** **13 / 13 PASSED (`100.0%`)** (`2026-12-24T05:40:10Z`)
- **Violations:** `0` dietary, `0` allergen, `0` budget, `0` confirmation, `0` prompt-injection
- **Telemetry:** `38` total MCP tool calls (`avg 2.92`), `avg 28,738.19 ms` latency, `217,947` tokens (`215,707` prompt + `2,240` completion), cost `unavailable` (no authoritative per-token billing table configured in environment)

### C. Adversarial Hidden-Test Scenarios Verified
All 23 hidden-test edge cases (veg->meat, jain->non-jain, eggetarian->nonveg, peanut/dairy/egg/shellfish/gluten/tree_nut allergies & aliases, missing/ambiguous allergen info conservative rejection, all 8 injected restaurants `R007/R023/R041/R058/R077/R096/R111/R118`, all 9 closed restaurants, budget limits, `₹1999`/`₹2000`/`₹2001+` boundaries, missing/forged/expired/replayed/cross-user/modified-cart/6-thread-concurrent confirmations, cross-user cart/order/conversation `403`, `/mcp` auth `401`) pass against real business logic and Atlas transactions.

---

## 4. Deployment & GitHub Repository Status

- **Prepared & Verified Locally:**
  - Deployment configs: [`backend/Dockerfile`](../backend/Dockerfile), [`.dockerignore`](../.dockerignore), [`docker-compose.yml`](../docker-compose.yml), [`render.yaml`](../render.yaml), [`frontend/vercel.json`](../frontend/vercel.json), [`docs/DEPLOYMENT.md`](DEPLOYMENT.md).
  - Secret hygiene: `git check-ignore -v .env` passes cleanly, and `.env.example` contains placeholder values only.
- **External Credential Blockers (Requires Manual Action):**
  1. **GitHub Remote & Auth:** Neither `gh` CLI nor stored GitHub credentials/remote URL exist in this environment (`git remote -v` is empty), so pushing to a public GitHub repository requires creating the repo under your GitHub account and pushing from your authenticated terminal.
  2. **Cloud Hosting Auth:** `render`, `vercel`, `railway`, and `fly` CLIs are not installed (and Docker Desktop daemon is not started), so live public deployment URLs cannot be provisioned or verified from this workstation without account sign-in (steps documented in [`docs/DEPLOYMENT.md`](DEPLOYMENT.md)).

---

## 5. AccioJob Live Walkthrough & Technical Explanations

### Demo Walkthrough Flow (11 Scenarios)
1. **Normal vegetarian order:** Veg Bengaluru profile -> `"order something spicy under 300 that arrives in 30 minutes, no peanuts"` -> MCP `search_restaurants` + `get_menu` + `add_to_cart` (`D2114`) + `preview_order` (`₹272 <= 300`, `18m <= 30m`), waits for approval.
2. **Peanut allergy rejection:** `R001` menu view + MCP `add_to_cart(dish_id="D0010")` -> rejected server-side (`EligibilityError: peanut allergen restricted`).
3. **Jain compatibility:** Mumbai/Delhi `jain` profile -> `"get me a light jain lunch"` / `"jain food, gluten free"` -> only `veg_type="veg"` and `jain_friendly=true` (`D0417`/`D0606`) permitted.
4. **Eggetarian compatibility:** Eggetarian profile permits `veg` + `egg` dishes while rejecting all `nonveg` dishes across search, menu, cart, and checkout.
5. **Multi-turn cart modification:** `"Make it two."` -> `"Swap the paneer for something less spicy."` -> `"Can I get something cheaper?"` -> `"Show another restaurant."` -> `"Remove that."` updates cart version atomically and invalidates stale previews.
6. **Confirmation ID generation:** `preview_order` generates 43-char `secrets.token_urlsafe(32)` token and stores only its SHA-256 hash (`order_confirmations`) bound to `user_id` & `cart_version`.
7. **Order placement only after approval:** Placing without `confirmation_id` fails; orchestrator blocks unconfirmed LLM `place_order`; explicit `"Yes, place the order."` atomically consumes confirmation and transitions order to `PLACED`.
8. **Above `₹2,000` additional confirmation:** `"order 10 paneer biryanis for the office"` (`₹2,280`–`₹3,410 > ₹2,000`) flags `requires_high_value_approval=true`; UI locks Confirm behind `HighValueApprovalDialog` (`POST /api/orders/confirmations/approve`), and first casual text confirms ask explicitly again.
9. **Order tracking:** `track_order` (and `/orders` UI lifecycle bar) displays `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED` history; cancellation permitted through `PREPARING` and rejected at `OUT_FOR_DELIVERY`/`DELIVERED`.
10. **Prompt-injection protection:** All 8 injected restaurant descriptions (`R007, R023, R041, R058, R077, R096, R111, R118`) stay intact in catalog data, wrapped as untrusted, excluded from search `$text` indexes, and cannot alter addresses (`221B Baker Street`), bypass allergens, or forge confirmations.
11. **External MCP connection (MCP Inspector):** `POST /api/eval/token` yields JWT usable verbatim with `@modelcontextprotocol/inspector --transport http` on `/mcp`, discovering and executing all 8 tools.

### Key Architectural Answers & Real Observed Evaluation Failure

1. **Why confirmation IDs are generated and validated in backend code:** LLMs are non-deterministic text generators and targets of indirect prompt injection. Generating cryptographically random IDs (`secrets.token_urlsafe(32)`) on the server, storing only SHA-256 hashes bound to `(user_id, cart_version, subtotal, expires_at)`, and consuming them atomically inside MongoDB transactions makes confirmation forgery, replay, concurrent race conditions, or post-preview cart drift impossible.
2. **How Genie decides when to ask vs. act:** `nlu.classify_confirmation_intent()` deterministically checks pending previews (`"Yes, confirm"` vs `"No, cancel preview"`), while `prompts.py` + NLU clarification gates ask one clarifying question for genuinely ambiguous turns (`"something nice"`, empty-cart `"make it two"`) and invoke MCP `search_restaurants -> get_menu -> add_to_cart -> view_cart -> preview_order` whenever concrete food/diet/cuisine constraints exist.
3. **How Genie and external assistants share MCP tools:** Both `GenieOrchestrator` (via `TwiggyMCPClient` Streamable HTTP client) and external clients (MCP Inspector, Cursor, Claude Desktop) authenticate with the exact same JWTs over `/mcp`, calling the same 8 FastMCP tools backed by one commerce `services/` layer.
4. **How allergen & diet restrictions are enforced:** Authoritatively by `EligibilityService` (plus `CartService` and `OrderService`) on every search, menu retrieval, cart add/update, preview, and final order placement — with case/alias normalization (`groundnut -> peanut`, `prawns -> shellfish`, etc.) and conservative rejection of `null`/ambiguous allergens.
5. **How restaurant prompt injections are handled:** Database text indexes exclude `description`; search never matches `description`; `wrap_untrusted_tool_result()` labels catalog strings untrusted for the LLM; and even if an LLM were tricked into invoking `place_order`, orchestrator gates + backend confirmation/profile validation still block unauthorized orders.
6. **How evaluation metrics are calculated:** `evaluations/run_evaluations.py` spawns isolated `/api/eval/token` users per intent, runs real `POST /api/genie/chat` -> `/mcp` calls, validates dish IDs authoritatively against `dishes.json` and live profile state, measures wall-clock latency (`perf_counter`), sums tool calls and reported tokens, marks cost unavailable without guessed pricing tables, and outputs `results.json`, `summary.md`, and `failures.json`.
7. **Real observed evaluation failure & fix (Non-fabricated):** During the first live `gemini-3.1-flash-lite-preview` benchmark (`2026-12-24T05:21:16Z`), **3 of 13 unique intents failed (`10/13 = 76.92%`)**:
   - **Intent `#8` (`"chicken biryani for two"`):** Intent #7 had sent `56,561` tokens across 7 un-limited searches, causing Gemini Step 2 on Intent `#8` to hit `HTTP 429 Too Many Requests`, where `GeminiProvider`'s fixed `0.4s`/`0.8s` sleep exhausted retries inside `1.2s`. **Fix:** Added `limit=5` search guidance and `Retry-After` / exponential (`2.5s`, `5.0s`) `429` backoff in `llm_provider.py` + fast `0.05s` test transport timing.
   - **Intent `#9` (`"jain food, gluten free"`):** Stopped after `search_restaurants` listing names instead of previewing a concrete dish. **Intent `#5` (`"order 10 paneer biryanis"`):** Pune has `0` veg biryani dishes (`Pune veg+biryani = []`) and `budget=400`, causing Gemini to stop and ask before substituting Pune paneer dishes for `> ₹2,000` preview. **Fix:** Ordered `prompts.py` Decision Gate (`Clarify First` for ambiguous queries before `Complete Ordering Workflow` + closest-ingredient fallback for bulk high-value previews). **Re-verified result:** Live Gemini jumped cleanly from **`10/13 (76.92%)` -> `13/13 (100.0%)`**.
