# Twiggy Genie – Deployment Architecture & Production Guide

## 1. Recommended Production Topology

Twiggy Genie uses **long-lived HTTP SSE streaming** (`POST /api/genie/chat`) and a **sessionful Streamable HTTP MCP endpoint** (`POST/GET/DELETE /mcp` tracking `Mcp-Session-Id` inside `FastMCP.session_manager`).

Because standard serverless functions tear down idle streams and isolate process memory across requests, deploy the FastAPI + MCP backend as a **persistent container web service** (e.g., Render, Railway, or Fly.io) running a **single Uvicorn worker process**, and host the built React SPA on **Vercel** or **Cloudflare Pages**.

```text
Browser / External MCP Client (MCP Inspector, Cursor, Claude Desktop)
   │  HTTPS
   ├──► Static Frontend Host (Vercel / Cloudflare Pages) ──► React SPA (dist/)
   │
   └──► Persistent Container Service (Render / Railway / Docker)
          └── FastAPI + FastMCP (/mcp + /api/* + /api/genie/chat SSE)
                 ├──► MongoDB Atlas (TLS + Replica Set Transactions)
                 └──► Gemini / Groq / OpenRouter REST SSE API
```

---

## 2. Deployment Artifacts Included

| File | Target Platform | Purpose |
| --- | --- | --- |
| [`backend/Dockerfile`](../backend/Dockerfile) | Any container host | Python 3.13 slim image copying `backend/` and canonical dataset fallback `data/twiggy_genie_v1/`, running single-process `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}` |
| [`.dockerignore`](../.dockerignore) | Docker builds | Excludes `.env`, `.venv/`, `frontend/node_modules/`, `dist/`, `.pytest_cache/` |
| [`docker-compose.yml`](../docker-compose.yml) | Local / VM Docker | Runs container with `.env` injection and `/health` check |
| [`render.yaml`](../render.yaml) | Render Web Service | Infrastructure-as-code Blueprint for Docker container deployment on Render with `/health` probe and explicit secret placeholders (`sync: false`) |
| [`frontend/vercel.json`](../frontend/vercel.json) | Vercel Static SPA | Builds Vite bundle (`dist/`) and rewrites client-side React Router paths to `/index.html` |

---

## 3. Production Environment Variables

### Backend Service (Render / Railway / Fly.io)

- `APP_ENV=production`
- `MONGODB_URI=<MongoDB Atlas SRV connection string>`
- `MONGODB_DB_NAME=twiggy_genie`
- `JWT_SECRET_KEY=<64-char cryptographically random hex string>`
- `LLM_PROVIDER=gemini` (or `groq` / `openrouter`)
- `LLM_MODEL=gemini-3.1-flash-lite-preview`
- `GEMINI_API_KEY=<provider key>` (and/or `GROQ_API_KEY` / `OPENROUTER_API_KEY`)
- `CORS_ORIGINS=https://twiggy-genie-frontend-kappa.vercel.app`
- `FRONTEND_ORIGIN=https://twiggy-genie-frontend-kappa.vercel.app`
- `MCP_SERVER_URL=https://twiggy-genie-backend-m955.onrender.com/mcp`
- `MCP_ISSUER_URL=https://twiggy-genie-backend-m955.onrender.com`
- `MCP_RESOURCE_SERVER_URL=https://twiggy-genie-backend-m955.onrender.com/mcp`
- `MCP_ALLOWED_HOSTS=127.0.0.1:*,localhost:*,[::1]:*,twiggy-genie-backend-m955.onrender.com,twiggy-genie-backend-m955.onrender.com:*`
- `MCP_ALLOWED_ORIGINS=https://twiggy-genie-frontend-kappa.vercel.app,https://twiggy-genie-backend-m955.onrender.com` *(append `http://localhost:6274,http://127.0.0.1:6274` only if using local browser MCP Inspector against Render; local dev `.env` / `.env.example` preserves `http://localhost:5173`, `http://127.0.0.1:5173`, and `:6274`)*

### Frontend Static Host (Vercel / Cloudflare Pages)

- `VITE_API_BASE_URL=https://twiggy-genie-backend-m955.onrender.com`

---

## 4. MongoDB Atlas Network & Order Simulator Notes

1. **Atlas IP Access List:** Permit egress IP ranges of the chosen container host (or `0.0.0.0/0` scoped cleanly with strong SCRAM-SHA-256 DB credentials and TLS).
2. **Idempotent Seeding:** Run `python backend/scripts/seed_database.py --repeat-check` once against production `MONGODB_URI` to populate all 120 restaurants, 3,000 dishes, and 30 explicit indexes.
3. **Order Simulator Worker:** Schedule `python backend/scripts/simulate_orders.py --once --step-seconds 15` via cron / Render Cron Job or keep `--watch` active for automatic order lifecycle progression.

---

## 5. Post-Deployment Smoke Verification Checklist

Once deployed over HTTPS, execute these exact verification checks before submission:

```powershell
# 1. Health check
curl -sS https://twiggy-genie-backend-m955.onrender.com/health

# 2. Mandatory evaluator token endpoint
$TOKEN = (Invoke-RestMethod -Method Post -Uri "https://twiggy-genie-backend-m955.onrender.com/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}').token

# 3. Remote HTTPS /mcp tool discovery & execution
npx @modelcontextprotocol/inspector --cli "https://twiggy-genie-backend-m955.onrender.com/mcp" `
  --transport http --header "Authorization: Bearer $TOKEN" --method tools/list
```

Then open `https://twiggy-genie-frontend-kappa.vercel.app`, register/login, browse Explore & Menus, run a Genie order through Preview + Explicit Confirmation, verify placement, track the order in `/orders`, and clean up test accounts.

---

## 6. Current Deployment Status

- **Frontend (Vercel):** Deployed and verified at https://twiggy-genie-frontend-kappa.vercel.app (`frontend/vercel.json`, `VITE_API_BASE_URL` pointing to Render).
- **Backend & MCP (Render):** Deployed and verified at https://twiggy-genie-backend-m955.onrender.com (`/health`, REST endpoints, `/api/genie/chat` SSE, and `/mcp` Streamable HTTP with all 8 tools).
- **GitHub Origin:** `https://github.com/goutam-vg/Twiggy-Genie.git` (`main`). Run `python backend/scripts/simulate_orders.py --once --step-seconds 15` (via cron/Render worker) if automated timed post-`PLACED` lifecycle transitions are needed in production.
