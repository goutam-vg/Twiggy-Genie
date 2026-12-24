# Checkpoint 06 Report – Twiggy MCP Server (`/mcp`)

**Project:** Twiggy Genie (`Twiggy-Genie/`)  
**Checkpoint:** 06 – Official Python MCP SDK Streamable HTTP Server Implementation  
**Status:** PASSED (**50 offline + 9 live MongoDB Atlas = 59/59 Pytest tests PASSED**, plus **MCP Inspector CLI `2.13.0` end-to-end verification PASSED**)

---

## 1. Deliverables & Files Created / Updated

| Artifact | Purpose |
| --- | --- |
| `backend/requirements.txt` | Added official Python MCP SDK dependency (`mcp>=1.9.0,<2.0.0`; `mcp==1.30.0` installed in `.venv`) |
| `backend/app/core/config.py`, `.env.example` | Added `MCP_ISSUER_URL`, `MCP_RESOURCE_SERVER_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`, and browser inspector CORS origins (`6274`) |
| `backend/app/services/cart_service.py` | Updated `add_item` so `clear_existing=True` clears cart items even within the same restaurant |
| `backend/app/mcp/__init__.py` | Package entrypoint exporting `create_mcp_server` |
| `backend/app/mcp/auth.py` | `TwiggyTokenVerifier` (`TokenVerifier`) & request-scoped `resolve_authenticated_user()` using `get_access_token()` + `AuthService.authenticate_token` |
| `backend/app/mcp/schemas.py` | Typed Pydantic v2 structured output models (`MCPMenuDishItem`, `SearchRestaurantsOutput`, `GetMenuOutput`, `CartToolOutput`, `PreviewOrderOutput`, `OrderToolOutput`) |
| `backend/app/mcp/tools/__init__.py`, `backend/app/mcp/tools/commerce_tools.py` | Registered all 8 MCP tools with `ToolAnnotations`, parameter validation, and delegation to existing commerce services |
| `backend/app/mcp/server.py` | `create_mcp_server()` configuring `FastMCP` (`streamable_http_path="/mcp"`, `AuthSettings`, `TransportSecuritySettings`) |
| `backend/app/main.py` | Mounted `mcp_server.streamable_http_app()` at `"/"` after REST routers, managed `mcp_server.session_manager.run()` inside FastAPI `lifespan`, and exposed `Mcp-Session-Id` / `Mcp-Protocol-Version` headers via `CORSMiddleware` |
| `backend/tests/mcp_test_helpers.py` | Loopback Uvicorn fixture, `trust_env=False` HTTP client, and real `mcp.client.streamable_http` session helper |
| `backend/tests/test_mcp_server.py` | Server startup, REST coexistence, strict `tools/list` schema & annotation verification, Origin (`403`) & Host (`421`) DNS-rebinding checks, CORS preflight/exposed headers |
| `backend/tests/test_mcp_auth.py` | Missing (`401`), invalid (`401`), expired (`401`), logged-out/revoked (`401`), and deleted-user (`401`) bearer token checks over HTTP `/mcp` |
| `backend/tests/test_mcp_tools.py` | Individual testing and schema validation of all 8 MCP tools including duplicate dish-ID resolution (`D0003` vs `D0004`) and `spice_level=0` preservation |
| `backend/tests/test_mcp_order_flow.py` | End-to-end ordering, missing/forged/replayed confirmation rejection, `jain`/`eggetarian`, modified-cart invalidation, closed restaurants, `> ₹2,000` explicit approval flow, and all 8 prompt-injection records |
| `backend/tests/test_mcp_user_isolation.py` | Cross-user isolation, `Mcp-Session-Id` hijacking rejection (`404`), concurrent isolated tool calls, and cross-user confirmation/order rejection |
| `backend/tests/test_live_mcp.py` | End-to-end Streamable HTTP `/mcp` verification against live MongoDB Atlas (`@pytest.mark.live_db`) |
| `docs/MCP_TOOLS.md`, `docs/API.md`, `README.md`, `ARCHITECTURE.md` | Full MCP tool specification, Streamable HTTP protocol/auth documentation, MCP Inspector commands, and Cursor / Claude Code / Claude Desktop config examples |

---

## 2. MCP Architecture & Authentication Summary

1. **Streamable HTTP at `/mcp`:** `FastMCP` runs inside FastAPI's `lifespan` via `mcp_server.session_manager.run()` and is mounted cleanly at `"/"` after REST routers with `streamable_http_path="/mcp"` so `POST /mcp`, `GET /mcp`, and `DELETE /mcp` work directly without `307` trailing-slash redirects.
2. **Unified Bearer Authentication:** `TwiggyTokenVerifier` validates every request's `Authorization: Bearer <token>` header via `AuthService.authenticate_token()` (signature, expiration, `token_revocations`, and user record check). `AuthSettings` uses `required_scopes=["twiggy:user"]` with `validate_token_resource=False`, allowing JWTs from `POST /api/eval/token` and `POST /api/auth/login` to connect directly to `/mcp`.
3. **Request-Scoped Identity & No `user_id` Parameters:** Tool handlers extract the user solely via `get_access_token()` (`resolve_authenticated_user`), never from tool arguments or global module state.
4. **Origin & DNS-Rebinding Protection:** `TransportSecuritySettings(enable_dns_rebinding_protection=True, ...)` validates `Host` (`421` on mismatch) and `Origin` (`403` on mismatch).
5. **Typed Schemas & Annotations:**
   - Read-only (`readOnlyHint=True, destructiveHint=False`): `search_restaurants`, `get_menu`, `view_cart`, `track_order`.
   - Non-destructive mutations (`readOnlyHint=False, destructiveHint=False`): `add_to_cart`, `preview_order`.
   - Destructive mutations (`readOnlyHint=False, destructiveHint=True`): `place_order`, `cancel_order`.
6. **Guardrail & Confirmation Security Reuse:** Every tool invokes the exact shared `services/` layer, preserving dietary enforcement, normalized/conservative allergen checks, all 8 untrusted prompt-injection restaurant descriptions, confirmation-ID hashing & atomic replay protection, and explicit `POST /api/orders/confirmations/approve` gating above `₹2,000`.

---

## 3. MCP Inspector CLI Verification (`@modelcontextprotocol/inspector` `2.13.0`)

Executed end-to-end against live FastAPI/Uvicorn + MongoDB Atlas using a freshly generated `POST /api/eval/token` bearer JWT (`diet="veg"`, `allergens=["peanut"]`, `city="Bengaluru"`, `budget=500`):

```text
INSPECTOR_TOOLS_LIST: ['search_restaurants', 'get_menu', 'add_to_cart', 'view_cart', 'preview_order', 'place_order', 'track_order', 'cancel_order']
INSPECTOR_SEARCH_TOTAL: 18
INSPECTOR_MENU_ELIGIBLE_DISHES: 18
INSPECTOR_CART_AFTER_ADD_SUBTOTAL: 286
INSPECTOR_VIEW_CART_VERSION: 2
INSPECTOR_PREVIEW_CONFIRMATION_LEN: 43
INSPECTOR_PLACED_ORDER: ord_8f92dca5d9b844fe PLACED
INSPECTOR_TRACK_STATUS: PLACED
INSPECTOR_CANCEL_STATUS: CANCELLED
INSPECTOR_REVOKED_REJECTED_EXIT: 3
MCP_INSPECTOR_VERIFICATION: PASSED
```

- Verified MCP Inspector CLI discovers all 8 tools, executes the entire order-to-cancellation flow via `/mcp`, and is immediately rejected (exit code `3`) once the token is revoked via `POST /api/auth/logout`.

---

## 4. Automated Test & Regression Results

All automated test suites ran **after** the final Checkpoint 06 code edit with zero failures and zero skipped tests:

| Suite | Command | Executed Scope | Observed Result |
| --- | --- | --- | --- |
| **MCP & Full Offline Regression** | `..\.venv\Scripts\pytest.exe -v -rs -m "not live_db"` | MCP Server, MCP Auth, MCP 8 Tools, MCP Order Flow, MCP Isolation + Checkpoints 01–05 offline tests | **50 passed, 9 deselected** in `595.16s` (`0:09:55`), exit `0` |
| **Live MongoDB Atlas End-to-End** | `..\.venv\Scripts\pytest.exe -v -rs -m live_db` | Live Atlas MCP complete flow (`test_live_mcp.py`) + Live Auth, Commerce, Seeding, Security/Concurrency | **9 passed, 50 deselected** in `87.58s` (`0:01:27`), exit `0` |

Environment & repository hygiene verified:
- `git check-ignore -v .env` confirmed `.env` is excluded via `.gitignore:15`.
- `.env.example` verified free of secret prefixes (`mongodb+srv://<...>` and `replace-with-a-64-char-...` placeholders intact).

---

## 5. Remaining Limitations

- **Genie AI Agent & React Frontend:** Deferred to Checkpoint 07 per implementation staging; `/mcp` currently exposes the complete tool backend ready for Genie integration.
- **Public HTTPS Hosting:** Deployment of the `/mcp` endpoint behind external HTTPS with production allowed hosts/origins will be executed in the deployment stage.
- **Desktop GUI Clients:** Remote Streamable HTTP was executed and verified directly via the official Python MCP SDK client and `@modelcontextprotocol/inspector` CLI (`2.13.0`); Cursor and Claude Desktop configs in [docs/MCP_TOOLS.md](MCP_TOOLS.md) provide client-ready configuration templates rather than GUI desktop automation runs.
