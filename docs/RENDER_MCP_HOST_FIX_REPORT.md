# Twiggy Genie – Render MCP Host Allowlist Fix & Verification Report

**Service URL:** `https://twiggy-genie-backend-m955.onrender.com`  
**MCP Endpoint:** `https://twiggy-genie-backend-m955.onrender.com/mcp`  
**Deployment Commit Tested Live:** `13940b8` (`origin/main`)

---

## 1. Incident & Root Cause

- **Symptom:** Requests to `GET /health` and `POST /api/eval/token` returned `HTTP 200`, while MCP Inspector CLI requests to `https://twiggy-genie-backend-m955.onrender.com/mcp` failed with **`HTTP 421 – Invalid Host header`** (reproduced prior to fix).
- **Root Cause:** `FastMCP.streamable_http_app()` passes `self.settings.transport_security` to `TransportSecurityMiddleware`. With `enable_dns_rebinding_protection=True`, `TransportSecuritySettings.allowed_hosts` defaulted in [`backend/app/core/config.py`](../backend/app/core/config.py) to `127.0.0.1:*,localhost:*,[::1]:*`, and `MCP_ALLOWED_HOSTS` was left blank (`sync: false`) in [`render.yaml`](../render.yaml). Incoming requests carrying `Host: twiggy-genie-backend-m955.onrender.com` were rejected with `HTTP 421`.

---

## 2. Configuration & Code Changes

1. **[`backend/app/core/config.py`](../backend/app/core/config.py):**
   - Added `twiggy-genie-backend-m955.onrender.com` and `twiggy-genie-backend-m955.onrender.com:*` to `mcp_allowed_hosts` defaults alongside `127.0.0.1:*,localhost:*,[::1]:*`.
   - Updated `cors_origins` and `mcp_allowed_origins` defaults to exact trusted development and Render origins (`http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:6274`, `http://127.0.0.1:6274`, `https://twiggy-genie-backend-m955.onrender.com`) — removing unrestricted wildcards.
   - Added `_clean_entries` to strip whitespace/trailing slashes on origins and explicitly discard unrestricted wildcard strings (`*`, `*:*`, `http://*`, `https://*`, `http://*:*`, `https://*:*`).
   - Added optional environment overrides `RENDER_EXTERNAL_HOSTNAME` (automatically supplied by Render at runtime) and `FRONTEND_ORIGIN` (to add an exact Vercel production origin cleanly without wildcards).
2. **[`backend/app/mcp/server.py`](../backend/app/mcp/server.py) & [`backend/app/main.py`](../backend/app/main.py):**
   - Preserved `enable_dns_rebinding_protection=True`, `TwiggyTokenVerifier` per-request JWT verification, `/mcp` mount ordering (`app.mount("/", mcp_http_app)` after REST routers), all 8 MCP tools, and all commerce/confirmation security logic untouched.
3. **[`render.yaml`](../render.yaml), [`.env.example`](../.env.example), & [`docs/DEPLOYMENT.md`](../docs/DEPLOYMENT.md):**
   - Configured non-secret production values (`CORS_ORIGINS`, `MCP_SERVER_URL`, `MCP_ISSUER_URL`, `MCP_RESOURCE_SERVER_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`) and exposed `FRONTEND_ORIGIN` (`sync: false`) cleanly for eventual Vercel deployment.
4. **[`backend/tests/test_mcp_server.py`](../backend/tests/test_mcp_server.py) & [`backend/tests/test_deployment_config.py`](../backend/tests/test_deployment_config.py):**
   - Added test assertions verifying `twiggy-genie-backend-m955.onrender.com` and `twiggy-genie-backend-m955.onrender.com:443` pass `POST /mcp`, exact origins `http://localhost:5173` & `http://127.0.0.1:5173` pass, wildcard entries (`*`, `https://*`) are discarded, `Host: evil.attacker.example` still returns `HTTP 421`, and `Origin: https://evil.attacker.example` still returns `HTTP 403`.

---

## 3. Manual Render Environment Variable Reference

*(Secrets omitted. Because `config.py` includes Render defaults and reads `RENDER_EXTERNAL_HOSTNAME`, `/mcp` already works even without manual changes; set `FRONTEND_ORIGIN` once Vercel deploys.)*

| Env Variable | Exact Production Value / Guidance |
| --- | --- |
| `MCP_ALLOWED_HOSTS` | `127.0.0.1:*,localhost:*,[::1]:*,twiggy-genie-backend-m955.onrender.com,twiggy-genie-backend-m955.onrender.com:*` |
| `MCP_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:6274,http://127.0.0.1:6274,https://twiggy-genie-backend-m955.onrender.com` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:6274,http://127.0.0.1:6274,https://twiggy-genie-backend-m955.onrender.com` |
| `FRONTEND_ORIGIN` | Set to exact `https://<your-vercel-app>.vercel.app` when Vercel domain is live (adds to both CORS and MCP allowed origins without wildcards) |
| `MCP_SERVER_URL` | `https://twiggy-genie-backend-m955.onrender.com/mcp` |
| `MCP_ISSUER_URL` | `https://twiggy-genie-backend-m955.onrender.com` |
| `MCP_RESOURCE_SERVER_URL` | `https://twiggy-genie-backend-m955.onrender.com/mcp` |

---

## 4. Verification Results

### A. Offline & Live Atlas Test Suites (Post-Fix)
- **Offline MCP & Deployment Suite:** `cd backend; ..\.venv\Scripts\pytest.exe -v -rs tests/test_deployment_config.py tests/test_mcp_server.py tests/test_mcp_auth.py tests/test_mcp_order_flow.py tests/test_mcp_tools.py tests/test_mcp_user_isolation.py tests/test_genie_mcp_integration.py`
  -> **`10 passed`** (`138.44s`, exit `0`).
- **Live Atlas MCP Authentication & Journey Suite:** `cd backend; ..\.venv\Scripts\pytest.exe -v -rs tests/test_live_mcp.py`
  -> **`1 passed`** (`20.23s`, exit `0`).

### B. Live Render Endpoint & MCP Inspector CLI Verification (`https://twiggy-genie-backend-m955.onrender.com`)

| # | Check | Observed Output | Status |
| ---: | --- | --- | :---: |
| **1** | `GET /health` | `HTTP 200` `{'status': 'ok', 'service': 'Twiggy Genie'}` | **PASS** |
| **2** | `POST /api/eval/token` | `HTTP 200`, payload keys `['token']` | **PASS** |
| **3** | MCP initialization (`/mcp`) | `HTTP 200`, `Twiggy Genie MCP Server`, `mcp-session-id` issued | **PASS** |
| **4** | `npx @modelcontextprotocol/inspector --cli ... --method tools/list` | Exit code `0` | **PASS** |
| **5** | All eight MCP tools discovered | `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` (`8/8`) | **PASS** |
| **6** | Valid bearer token tool execution | `tools/call search_restaurants (city=Bengaluru)` exit `0`, `isError=False` | **PASS** |
| **7** | Missing bearer token | `POST /mcp` -> `HTTP 401` | **PASS** |
| **8** | Invalid bearer token | `POST /mcp` -> `HTTP 401` | **PASS** |
| **9** | Revoked bearer token (`POST /api/auth/logout`) | `POST /mcp` -> `HTTP 401`; MCP Inspector CLI non-zero exit | **PASS** |
| **—** | Origin security check | `Origin: https://evil.attacker.example` -> `HTTP 403`; `Origin: http://localhost:5173` -> `HTTP 200` | **PASS** |
