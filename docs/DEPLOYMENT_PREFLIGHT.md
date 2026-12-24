# Twiggy Genie – Render & Vercel Deployment Preflight Report

**Audit Date (IST):** `2026-12-24`  
**Scope:** Render backend preparation, Docker container readiness, `/mcp` Streamable HTTP & Genie SSE compatibility, Vite/Vercel SPA integration, and production configuration security.  
**Deployment Executed?** **No** (`Do not deploy yet` honored — preflight audit, minimal fixes, and local verification only).

---

## 1. Inspected Repository Artifacts

| Area | File Path | Observed Role |
| --- | --- | --- |
| **Render Blueprint** | [`render.yaml`](../render.yaml) | Docker web service definition (`twiggy-genie-backend`), `/health` probe, env var declarations |
| **Container Build** | [`backend/Dockerfile`](../backend/Dockerfile) & [`.dockerignore`](../.dockerignore) | Python 3.13 slim image copying `backend/` and `data/twiggy_genie_v1/`, running single Uvicorn worker |
| **Backend Config** | [`backend/app/core/config.py`](../backend/app/core/config.py) & [`.env.example`](../.env.example) | `Settings` (Pydantic Settings v2); `.env.example` lives at repository root (no separate `backend/config.py`) |
| **FastAPI & Mounts** | [`backend/app/main.py`](../backend/app/main.py) & [`backend/app/mcp/server.py`](../backend/app/mcp/server.py) | Lifespan Atlas connection, REST routers, CORSMiddleware, `/health`, `/mcp` mount (`FastMCP`) |
| **Genie Targets** | [`backend/app/api/routes_genie.py`](../backend/app/api/routes_genie.py) & [`backend/app/agent/mcp_client.py`](../backend/app/agent/mcp_client.py) | `_resolve_internal_targets`, Streamable HTTP MCP client (`TwiggyMCPClient`), internal REST clients |
| **Frontend API / SSE** | [`frontend/src/services/api.ts`](../frontend/src/services/api.ts) & [`frontend/src/services/sse.ts`](../frontend/src/services/sse.ts) | `VITE_API_BASE_URL` resolution and incremental `ReadableStream` SSE client |
| **Vercel Routing** | [`frontend/vercel.json`](../frontend/vercel.json) & [`frontend/src/App.tsx`](../frontend/src/App.tsx) | Static Vite `dist/` build, SPA rewrite to `/index.html`, `<BrowserRouter>` routes |

---

## 2. 12-Point Preflight Verification Matrix

| # | Requirement | Status | Verified Details |
| ---: | --- | :---: | --- |
| **1** | Render points to existing Dockerfile | **PASS** | [`render.yaml`](../render.yaml) specifies `runtime: docker`, `dockerfilePath: ./backend/Dockerfile`, and `dockerContext: .` at Git repo root (`Twiggy-Genie/`). |
| **2** | Docker context includes backend files | **PASS** | [`backend/Dockerfile`](../backend/Dockerfile) copies `backend/requirements.txt`, `backend/`, and `data/twiggy_genie_v1/` into `/app/...`, matching `PROJECT_ROOT` in [`config.py`](../backend/app/core/config.py). [`.dockerignore`](../.dockerignore) excludes `.env`, `.venv`, `frontend/node_modules`, `frontend/dist`, `frontend/test-results`. *(Note: local Docker engine image build was not executed in this workspace because `.docker/config.json` returned access denied.)* |
| **3** | Uvicorn binds to `0.0.0.0` | **PASS** | Dockerfile `CMD` binds `--host 0.0.0.0` cleanly on a single process so `FastMCP.session_manager` keeps `Mcp-Session-Id` state consistent. |
| **4** | Uses Render's `PORT` env var | **PASS** | Dockerfile runs `--port ${PORT:-8000}` and `Settings.port` binds cleanly to Render's injected `PORT` (e.g., `10000`). `PORT` is intentionally not hardcoded in `render.yaml`. |
| **5** | `/health` works | **PASS** | Registered on FastAPI before `app.mount("/", mcp_http_app)`, returns `{"status": "ok", "service": "Twiggy Genie"}` (`HTTP 200`) without auth or MCP `Host` header interception. |
| **6** | MongoDB Atlas is environment-based | **PASS** | `MongoDatabaseManager` reads `MONGODB_URI`, `MONGODB_DB_NAME`, and `MONGODB_SERVER_SELECTION_TIMEOUT_MS` via `Settings`, redacting credentials on logs/errors (`redact_mongo_uri`). |
| **7** | MCP remains mounted at `/mcp` | **PASS** | `FastMCP(..., streamable_http_path="/mcp")` mounted at `/` after REST routers in [`main.py`](../backend/app/main.py); `POST/GET/DELETE /mcp` verified in live Uvicorn tests. |
| **8** | SSE streaming works | **PASS** | `POST /api/genie/chat` emits `StreamingResponse(media_type="text/event-stream")` with `Cache-Control: no-cache`, `Connection: keep-alive`, `X-Accel-Buffering: no`, `X-Conversation-Id`, `PYTHONUNBUFFERED=1`, and CORS `expose_headers`. Frontend reads via `fetch` `ReadableStream`. |
| **9** | Genie MCP client uses production URL | **FIXED -> PASS** | Updated [`backend/Dockerfile`](../backend/Dockerfile) (`--proxy-headers --forwarded-allow-ips='*'`), [`render.yaml`](../render.yaml) (added `MCP_SERVER_URL`), and `_resolve_internal_targets` in [`routes_genie.py`](../backend/app/api/routes_genie.py) (honors `X-Forwarded-Proto` + `MCP_SERVER_URL` / `MCP_RESOURCE_SERVER_URL`) so HTTPS production URLs resolve cleanly without HTTP `301` redirect failures. |
| **10** | Frontend URL configurable via Vite env | **PASS** | [`api.ts`](../frontend/src/services/api.ts) reads `import.meta.env.VITE_API_BASE_URL` (trailing slashes stripped), and [`sse.ts`](../frontend/src/services/sse.ts) reuses `API_BASE_URL`. |
| **11** | Vercel SPA routing supports `/login`, `/genie`, `/orders` | **PASS** | [`frontend/vercel.json`](../frontend/vercel.json) defines `buildCommand: "npm run build"`, `outputDirectory: "dist"`, and `rewrites: [{ "source": "/(.*)", "destination": "/index.html" }]`; [`App.tsx`](../frontend/src/App.tsx) uses `<BrowserRouter>` and [`frontend/dist/index.html`](../frontend/dist/index.html) loads assets from root `/assets/...`. |
| **12** | Production CORS accepts Vercel domain | **FIXED -> PASS** | `CORSMiddleware` reads `CORS_ORIGINS` and exposes `Mcp-Session-Id`, `Mcp-Protocol-Version`, `X-Conversation-Id`. Updated [`config.py`](../backend/app/core/config.py) to strip accidental trailing slashes in `cors_origins_list` and `mcp_allowed_origins_list`. Verified via live Uvicorn `OPTIONS` + `GET` CORS test for `https://twiggy-genie.vercel.app`. |

---

## 3. Exact Render Environment Variable Names (From `Settings` & `render.yaml`)

*(All secret values omitted.)*

### Required in Render Dashboard (`sync: false` or Blueprint values)
- `APP_ENV` (`production`)
- `MONGODB_URI` (MongoDB Atlas `mongodb+srv://...` URI)
- `MONGODB_DB_NAME` (`twiggy_genie`)
- `JWT_SECRET_KEY` (cryptographically random secret, **>= 32 chars**, non-placeholder)
- `LLM_PROVIDER` (`gemini` | `groq` | `openrouter` | `deterministic`)
- `LLM_MODEL` (e.g., `gemini-3.1-flash-lite-preview`)
- Provider API key matching active `LLM_PROVIDER`:
  - `GEMINI_API_KEY` (when `LLM_PROVIDER=gemini`)
  - `GROQ_API_KEY` (when `LLM_PROVIDER=groq`)
  - `OPENROUTER_API_KEY` (when `LLM_PROVIDER=openrouter`)
- `CORS_ORIGINS` (`http://localhost:5173,http://127.0.0.1:5173,http://localhost:6274,http://127.0.0.1:6274,https://twiggy-genie-backend-m955.onrender.com` plus eventual Vercel domain)
- `FRONTEND_ORIGIN` *(optional exact Vercel origin added cleanly to both CORS & MCP origins without wildcards)*
- `MCP_SERVER_URL` (`https://twiggy-genie-backend-m955.onrender.com/mcp`)
- `MCP_ISSUER_URL` (`https://twiggy-genie-backend-m955.onrender.com`)
- `MCP_RESOURCE_SERVER_URL` (`https://twiggy-genie-backend-m955.onrender.com/mcp`)
- `MCP_ALLOWED_HOSTS` (`127.0.0.1:*,localhost:*,[::1]:*,twiggy-genie-backend-m955.onrender.com,twiggy-genie-backend-m955.onrender.com:*`)
- `MCP_ALLOWED_ORIGINS` (`http://localhost:5173,http://127.0.0.1:5173,http://localhost:6274,http://127.0.0.1:6274,https://twiggy-genie-backend-m955.onrender.com`)

### Automatically Supplied by Render / Optional Overrides in [`config.py`](../backend/app/core/config.py)
- Runtime-injected by Render: `PORT`, `RENDER_EXTERNAL_HOSTNAME`
- Optional with defaults in `Settings`: `APP_NAME`, `HOST`, `MONGODB_SERVER_SELECTION_TIMEOUT_MS`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `EVAL_TOKEN_EXPIRE_MINUTES`, `DATASET_DIR`, `DELIVERY_AVG_SPEED_KMPH`, `BASE_HANDOFF_MINUTES`, `ORDER_LIFECYCLE_STEP_SECONDS`, `HIGH_VALUE_APPROVAL_THRESHOLD_INR`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_TEMPERATURE`

### Required in Vercel Frontend Project Settings
- `VITE_API_BASE_URL` (`https://<your-render-service>.onrender.com` — must be set before `npm run build`, because Vite inlines `import.meta.env.*` at build time)

---

## 4. Issues Discovered & Corrected During Preflight

1. **Reverse-Proxy Scheme Downgrade in Genie Internal Clients (Fixed):** Behind Render's TLS reverse proxy, Uvicorn previously omitted `--proxy-headers`, causing `request.url.scheme` in `_resolve_internal_targets` to evaluate to `"http"` rather than `"https"`. Fixed in [`backend/Dockerfile`](../backend/Dockerfile) (`--proxy-headers --forwarded-allow-ips='*'`) and [`routes_genie.py`](../backend/app/api/routes_genie.py) (`X-Forwarded-Proto` + `MCP_SERVER_URL` / `MCP_RESOURCE_SERVER_URL` resolution).
2. **`MCP_SERVER_URL` & `OPENROUTER_API_KEY` Missing From Blueprint / `.env.example` (Fixed):** Added `MCP_SERVER_URL` and `OPENROUTER_API_KEY` (`sync: false`) to [`render.yaml`](../render.yaml), and aligned [`MCP_ISSUER_URL`, `MCP_RESOURCE_SERVER_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`] in [`.env.example`](../.env.example).
3. **Trailing Slash Mismatch Risk in CORS & MCP Origins (Fixed):** Normalized `.rstrip("/")` on every entry in `cors_origins_list` and `mcp_allowed_origins_list` in [`config.py`](../backend/app/core/config.py).

---

## 5. Operational Checklist & Remaining Risks Before Deploying

1. **`MCP_ISSUER_URL` / `MCP_RESOURCE_SERVER_URL` Must Never Be Empty Strings:** [`mcp/server.py`](../backend/app/mcp/server.py) parses both with Pydantic `AnyHttpUrl`. Setting either to `""` in Render will fail container boot with a `ValidationError`.
2. **`MCP_ALLOWED_HOSTS` Must Include the Exact Render Hostname:** Leaving `MCP_ALLOWED_HOSTS` at default (`127.0.0.1:*,localhost:*,[::1]:*`) causes `TransportSecurityMiddleware` to reject every external `/mcp` request with `HTTP 421 Invalid Host header`.
3. **MongoDB Atlas Network Access List:** Startup runs `manager.ping()` synchronously (`MONGODB_SERVER_SELECTION_TIMEOUT_MS=8000`). Permit Render's outbound IPs (or `0.0.0.0/0` scoped cleanly with SCRAM credentials and TLS) in MongoDB Atlas Network Access before deploying.
4. **Database Seeding Scope:** [`main.py`](../backend/app/main.py) creates collections and indexes on boot, **not** catalog documents. If deploying to a fresh database name, run `python backend/scripts/seed_database.py --repeat-check` against `MONGODB_URI` once so all `120` restaurants and `3,000` dishes exist.
5. **Render Free Tier Sleep & Single-Process Constraint:** `render.yaml` uses `plan: free`, which spins down after 15 minutes of inactivity (30–50s cold starts; resets in-memory `FastMCP.session_manager` MCP sessions cleanly while persisting DB state). Always keep instance count `= 1` and single Uvicorn worker for sessionful `/mcp`.
6. **Password Reset in Production (`APP_ENV=production`):** `AuthService` suppresses `preview_reset_token` from `POST /api/auth/forgot-password` responses when `APP_ENV=production`, and no outbound SMTP provider is integrated; self-service password reset links require an external email integration if needed in production.
7. **Order Lifecycle Background Progression:** [`simulate_orders.py`](../backend/scripts/simulate_orders.py) is a standalone script; schedule a Render Cron Job (`--once`) or background worker (`--watch`) if automatic timed progression beyond `PLACED` is desired in production.
8. **Vercel Preview URLs & CORS:** Add any Vercel preview URL (`https://<branch-preview>.vercel.app`) to `CORS_ORIGINS` and `MCP_ALLOWED_ORIGINS` if testing non-production preview branches, and configure Vercel **Root Directory** as `frontend` (since `vercel.json` sits at `frontend/vercel.json`).
9. **Local Docker Engine Verification:** Docker CLI is present (`29.9.2`), but `docker info` hit `.docker/config.json: Access is denied` in this environment, so building and running the image via `docker build` should be verified cleanly on Render's builder or an authorized local Docker daemon.

---

## 6. Verification Executed After Preflight Fixes

- **Command:** `cd backend; ..\.venv\Scripts\pytest.exe -v -rs tests/test_deployment_config.py tests/test_mcp_server.py tests/test_genie_mcp_integration.py tests/test_genie_streaming.py tests/test_database_models.py`
- **Result:** **`14 passed` (`0` failed, `122.71s`)** covering [`test_deployment_config.py`](../backend/tests/test_deployment_config.py) (`2/2`), [`test_mcp_server.py`](../backend/tests/test_mcp_server.py) (`1/1`), [`test_genie_mcp_integration.py`](../backend/tests/test_genie_mcp_integration.py) (`2/2`), [`test_genie_streaming.py`](../backend/tests/test_genie_streaming.py) (`3/3`), and [`test_database_models.py`](../backend/tests/test_database_models.py) (`6/6`).
