# Twiggy Genie

AI-powered food ordering platform built with **FastAPI**, **MongoDB Atlas (PyMongo)**, **Official Python MCP SDK**, **Genie AI Agent**, and **React + TypeScript + Tailwind CSS**.

> **Current Build Progress:** Checkpoints 01–09 complete & verified (Dataset Audit, MongoDB Atlas, Auth, Commerce Backend, Security Guardrails, Streamable HTTP MCP Server, Genie AI Agent, React TypeScript UI, 40-Intent Atlas Evaluation & Live Gemini Benchmark).

---

## Tech Stack

- **Backend:** Python 3.13, FastAPI, Pydantic v2, PyMongo, Argon2id (`argon2-cffi`), PyJWT, async `httpx`
- **Frontend:** React 19, Vite 7, TypeScript 5.8, Tailwind CSS v4, Lucide icons, React Router v7
- **MCP Server & Client:** Official Python MCP SDK (`mcp==1.30.0`, `FastMCP` Streamable HTTP at `/mcp`, `ClientSession` adapter in `app/agent/mcp_client.py`)
- **AI Agent (Genie):** Configurable multi-provider streaming LLM orchestrator (`GeminiProvider`, `Groq` / `OpenRouter` OpenAI-compatible SSE, `DeterministicTestProvider`), NLU constraints, multi-turn conversation memory, strict confirmation & `> ₹2,000` security gates
- **Database:** MongoDB Atlas (8 collections, 25 indexes including `$text` and TTL indexes)
- **Testing:** Pytest (`74` offline + `10` live Atlas + `1` opt-in live Gemini), Playwright Chromium (`5/5` E2E specs), `mongomock`, `httpx` / FastAPI `TestClient`, MCP Inspector CLI (`@modelcontextprotocol/inspector`)
- **Dataset:** Official `twiggy_genie_v1` (120 restaurants, 3,000 dishes, 40 intents across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune)

---

## Project Structure

```text
Twiggy-Genie/
├── backend/
│   ├── app/
│   │   ├── agent/          # Genie AI Agent orchestrator, LLM providers, NLU, & real MCP client
│   │   ├── api/            # FastAPI routers (auth, profile, eval, restaurants, cart, orders, genie)
│   │   ├── core/           # Settings, Argon2id/JWT security, typed exceptions
│   │   ├── database/       # Atlas connection manager, indexes, idempotent seeder
│   │   ├── mcp/            # Official Python MCP SDK Streamable HTTP server (/mcp) & 8 tools
│   │   │   └── tools/      # Typed MCP tool registrations delegating to commerce services
│   │   ├── models/         # Pydantic document models for all 8 collections
│   │   ├── repositories/   # Typed MongoDB repositories
│   │   ├── schemas/        # Request/response API contracts
│   │   ├── services/       # Authoritative commerce, ETA, eligibility, auth, simulator services
│   │   └── main.py         # FastAPI application factory, CORS & /mcp lifespan integration
│   ├── scripts/
│   │   ├── seed_database.py
│   │   └── simulate_orders.py
│   ├── tests/
│   ├── pyproject.toml
│   └── requirements.txt
├── data/
│   ├── raw/twiggy_genie_v1.zip
│   ├── twiggy_genie_v1/
│   └── dataset_audit.json
├── docs/
│   ├── API.md
│   ├── DEPLOYMENT.md
│   ├── FINAL_SUBMISSION_REPORT.md
│   ├── FRONTEND.md
│   ├── GENIE_AGENT.md
│   ├── HOME_AND_GENIE_REDESIGN_REPORT.md
│   ├── LOGIN_REDESIGN_REPORT.md
│   ├── MCP_TOOLS.md
│   ├── TESTING.md
│   ├── CHECKPOINT_01_REPORT.md
│   ├── CHECKPOINT_02_REPORT.md
│   ├── CHECKPOINT_03_REPORT.md
│   ├── CHECKPOINT_04_REPORT.md
│   ├── CHECKPOINT_05_SECURITY_REPORT.md
│   ├── CHECKPOINT_06_REPORT.md
│   ├── CHECKPOINT_07_REPORT.md
│   └── CHECKPOINT_08_REPORT.md
├── evaluations/
│   ├── reports/
│   │   ├── results.json
│   │   ├── summary.md
│   │   ├── failures.json
│   │   └── live_gemini_summary.md
│   └── run_evaluations.py
├── backend/Dockerfile
├── docker-compose.yml
├── render.yaml
├── frontend/vercel.json
├── evaluations/
├── frontend/
├── ARCHITECTURE.md
├── .env.example
└── .gitignore
```

---

## Setup & Installation

### 1. Create Virtual Environment & Install Backend Dependencies

```powershell
cd Twiggy-Genie
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env` (excluded from Git by `.gitignore`) and populate:

- `MONGODB_URI`: MongoDB Atlas connection string
- `MONGODB_DB_NAME`: `twiggy_genie`
- `JWT_SECRET_KEY`: cryptographically random secret (>= 32 chars)
- `CORS_ORIGINS`: comma-separated browser origins (includes `http://localhost:5173`, `http://localhost:6274`, `http://127.0.0.1:6274`)
- `MCP_ISSUER_URL` / `MCP_RESOURCE_SERVER_URL`: base server URL and `/mcp` resource URL
- `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS`: DNS-rebinding & Origin allowlist for `/mcp`
- `LLM_PROVIDER` / `LLM_MODEL` / `GEMINI_API_KEY` / `GROQ_API_KEY` / `OPENROUTER_API_KEY`: Genie AI provider configuration (`gemini`, `groq`, `openrouter`, or `deterministic` for offline CI)

---

## Database Seeding (Idempotent)

```powershell
# Validate dataset locally without connecting to Atlas
.\.venv\Scripts\python.exe backend\scripts\seed_database.py --dry-run

# Seed MongoDB Atlas, create all 25 indexes, and verify repeat-run idempotency
.\.venv\Scripts\python.exe backend\scripts\seed_database.py --repeat-check
```

---

## Running the Backend API

```powershell
cd Twiggy-Genie\backend
..\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive OpenAPI documentation is available at `http://localhost:8000/docs`, and the authenticated remote MCP Streamable HTTP endpoint is mounted at `http://localhost:8000/mcp`.

---

## Running the React Frontend UI

```powershell
cd Twiggy-Genie\frontend
npm install
npm run build         # Type-check & production Vite bundle
npm run dev           # Starts http://127.0.0.1:5173 (calls backend at VITE_API_BASE_URL, default http://localhost:8000)
```

See [docs/FRONTEND.md](docs/FRONTEND.md) for routes, SSE stream parsing, `sessionStorage` trade-offs, and `> ₹2,000` approval workflow details.

---

## Order Lifecycle Simulator

Advance orders deterministically (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`):

```powershell
# Advance a specific order by 1 step
.\.venv\Scripts\python.exe backend\scripts\simulate_orders.py --order-id ord_123456 --steps 1

# Run one batch sweep for all orders whose interval elapsed (cron/serverless-friendly)
.\.venv\Scripts\python.exe backend\scripts\simulate_orders.py --once --step-seconds 15

# Run a continuous worker loop
.\.venv\Scripts\python.exe backend\scripts\simulate_orders.py --watch --step-seconds 15
```

---

## Evaluator Quickstart (`POST /api/eval/token` + `/mcp`)

```powershell
$resp = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$token = $resp.token

# Inspect all 8 MCP tools over Streamable HTTP using the official MCP Inspector CLI
npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http `
  --header "Authorization: Bearer $token" `
  --method tools/list
```

Use `Authorization: Bearer <token>` on `/mcp` as well as REST routes (`/api/me`, `/api/restaurants`, `/api/cart`, `/api/orders`). See [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md), [docs/API.md](docs/API.md), and [ARCHITECTURE.md](ARCHITECTURE.md) for full details and Claude Desktop / Cursor connection guides.

---

## Running Tests

```powershell
cd Twiggy-Genie\backend

# Offline test suite (Checkpoints 01–07 via mongomock and DeterministicTestProvider)
..\.venv\Scripts\pytest.exe -v -rs -m "not live_db and not live_llm"

# Genie Agent-only offline tests over real Uvicorn + /mcp
..\.venv\Scripts\pytest.exe -v -rs -k "genie" -m "not live_db and not live_llm"

# MCP-only offline tests over real Uvicorn Streamable HTTP
..\.venv\Scripts\pytest.exe -v -rs -k "mcp" -m "not live_db and not live_llm"

# Live MongoDB Atlas test suite (requires MONGODB_URI and JWT_SECRET_KEY in .env)
..\.venv\Scripts\pytest.exe -v -rs -m live_db
```

### Frontend E2E Verification (Playwright Chromium)

```powershell
cd Twiggy-Genie\frontend
npx playwright test --reporter=list
```

---

## AccioJob Evaluation & Actual Metrics

Run the official 40-intent benchmark (`data/twiggy_genie_v1/intents.json`) through real `POST /api/eval/token` -> `POST /api/genie/chat` SSE -> Streamable HTTP `/mcp` -> MongoDB Atlas:

```powershell
cd Twiggy-Genie

# All 40 official intents (Atlas)
.\.venv\Scripts\python.exe evaluations\run_evaluations.py --db atlas --provider deterministic

# Representative 13 unique intent templates on live Gemini 3.1 Flash Lite Preview
.\.venv\Scripts\python.exe evaluations\run_evaluations.py --db atlas --provider gemini --model gemini-3.1-flash-lite-preview --intents 1,2,3,4,5,6,7,8,9,10,11,12,13 --delay 4.0 --out-prefix live_gemini_
```

| Evaluation Suite | Intents | Task Success | Violations (Diet/Allergen/Budget/Confirm/Injection) | Avg Tool Calls | Avg Latency | Tokens |
| --- | :---: | :---: | :---: | ---: | ---: | ---: |
| **40-Intent Official Benchmark (Live Atlas, `deterministic`)** | `40` | **`40/40 (100.0%)`** | `0 / 0 / 0 / 0 / 0` | `3.60` | `6,194.22 ms` | `16,001` |
| **13 Unique Templates (Live Atlas + `gemini-3.1-flash-lite-preview`)** *(pre-redesign Checkpoint 09 run)* | `13` | **`13/13 (100.0%)`** | `0 / 0 / 0 / 0 / 0` | `2.92` | `28,738.19 ms` | `217,947` |

*(Cost is reported as `unavailable` because no authoritative billing pricing schedule is configured in local runtime settings; all generated outputs are saved in `evaluations/reports/`. See [docs/HOME_AND_GENIE_REDESIGN_REPORT.md](docs/HOME_AND_GENIE_REDESIGN_REPORT.md) for full UI/UX redesign details.)*

### Latest Regression Totals (Verified Post-Final-Edit)
- **Pytest Offline Suite:** `74 passed, 11 deselected` (`1301.95s`)
- **Pytest Live MongoDB Atlas Suite:** `10 passed, 75 deselected` (`122.49s`) *(plus `1` opt-in `live_llm` Gemini test deselected in offline/live_db runs)*
- **TypeScript & Frontend Build:** `npx tsc --noEmit` exit `0`; `npm run build` (`18.91s`, `1816` modules)
- **Playwright Chromium E2E:** `5/5 passed` (`1.9m`, exit `0`; tests `1`–`5`, covering split-screen Login/Reset, food-first Homepage, Search, Veg/Non-Veg mode sync, Genie cards, ordering, `> ₹2,000` approval, tracking, cancellation, and mobile layouts)
- **MCP Inspector CLI (`/mcp` Live Atlas):** All 8 tools listed & executed + revoked-token exit `3` verified

---

## Deployment & Repository Status

- **Container & Static Hosting Blueprints:** See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [backend/Dockerfile](backend/Dockerfile), [render.yaml](render.yaml), and [frontend/vercel.json](frontend/vercel.json) (uses single-process persistent Uvicorn so `/mcp` Streamable HTTP sessions & SSE remain intact).
- **Testing & Final Audit Docs:** [docs/TESTING.md](docs/TESTING.md), [docs/FINAL_SUBMISSION_REPORT.md](docs/FINAL_SUBMISSION_REPORT.md).
- **Deployment / GitHub Notes:** Cloud hosting CLIs and GitHub remote authentication are not configured in this local environment, so external HTTPS URLs and remote push require running `git remote add origin ... && git push` and connecting Render/Vercel with your credentials per [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
