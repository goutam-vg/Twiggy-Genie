# Twiggy Genie – Comprehensive Testing Guide

All automated backend, MCP, adversarial security, Genie AI, intent evaluation, and Playwright browser tests live in `backend/tests/`, `frontend/tests/`, and `evaluations/`.

---

## 1. Test Suites Overview

| Category | Location | Execution Mode | Coverage |
| --- | --- | --- | --- |
| **Dataset & Models** | `backend/tests/test_seeding.py`, `test_database_models.py` | Offline + Live Atlas | 120 restaurants, 3,000 dishes, `spice_level=0..5`, duplicates, 8 injection IDs preserved, idempotent seeding |
| **Repositories** | `backend/tests/test_repositories.py`, `test_live_mongodb.py` | Offline + Live Atlas | 8 collections, 30 explicit indexes (excluding `_id_`), `$text` search exclusion of `description`, atomic confirmation locking |
| **Auth & Profile** | `backend/tests/test_auth_api.py`, `test_live_auth.py` | Offline + Live Atlas | Argon2id hashing, `/api/eval/token` exact contract, JWT validation, revocations, cross-user `403` |
| **Commerce & Simulator** | `backend/tests/test_commerce_api.py`, `test_live_commerce.py` | Offline + Live Atlas | Filters, ETA Haversine + city fallback, 9 closed restaurants, cart versioning, snapshots, cancellations, simulator transitions |
| **Security & Adversarial** | `backend/tests/test_guardrails.py`, `test_confirmation_security.py`, `test_prompt_injection.py`, `test_user_isolation.py`, `test_adversarial_security.py`, `test_live_security.py` | Offline + Live Atlas | All 4 diets, 7 allergens + ambiguous checks, 8 prompt-injection records, 10 confirmation failure modes, `₹1999/2000/2001+` boundary, 6-thread replay & Atlas tx rollback, 3-user isolation |
| **MCP Server (`/mcp`)** | `backend/tests/test_mcp_*.py`, `test_live_mcp.py` | Offline + Live Atlas | Official `mcp` SDK Streamable HTTP transport, `tools/list`, Origin (`403`) & Host (`421`) DNS-rebinding guards, all 8 tools, `/api/eval/token` interop, session hijacking rejection |
| **Genie AI Agent** | `backend/tests/test_genie_*.py`, `test_live_genie.py` | Offline + Live Atlas + Live LLM | Zero direct commerce imports, real MCP client tool calls, SSE streaming & disconnect abort, multi-turn swaps/edits, clarifications, `> ₹2,000` gate, 8 injections, `gemini-3.1-flash-lite-preview` smoke |
| **AccioJob 40 Intents** | `evaluations/run_evaluations.py` | Live Atlas / Mock / Gemini | Official `data/twiggy_genie_v1/intents.json` (all 40 intents deterministic + all 13 unique templates on live `gemini-3.1-flash-lite-preview`) |
| **React E2E Browser** | `frontend/tests/twiggy.spec.ts` | Playwright Chromium (`5` specs) | Auth & Login/Reset, Home, Explore, Menu, Genie MCP, Preview, Confirm, `> ₹2,000` modal, Prompt Injection, Orders track/cancel, Profile edit, History, `401` expiry, `390x844` Mobile |

---

## 2. Exact Execution Commands

### Backend Suites (`backend/`, `87` total collected tests)

```powershell
cd Twiggy-Genie\backend

# 1. Full offline test suite (76 tests via mongomock & DeterministicTestProvider)
..\.venv\Scripts\pytest.exe -v -rs -m "not live_db and not live_llm"

# 2. Live MongoDB Atlas test suite (10 tests; requires .env)
..\.venv\Scripts\pytest.exe -v -rs -m live_db

# 3. Opt-in Live Gemini Smoke (1 test; requires GEMINI_API_KEY & RUN_LIVE_LLM_SMOKE=1)
$env:RUN_LIVE_LLM_SMOKE="1"
..\.venv\Scripts\pytest.exe -v -rs -m live_llm
```

### Official 40-Intent Evaluation (`Twiggy-Genie/`)

```powershell
cd Twiggy-Genie

# All 40 official intents against Live MongoDB Atlas + MCP + Genie
.\.venv\Scripts\python.exe evaluations\run_evaluations.py --db atlas --provider deterministic

# Representative 13-template benchmark using live Gemini 3.1 Flash Lite Preview
.\.venv\Scripts\python.exe evaluations\run_evaluations.py --db atlas --provider gemini --model gemini-3.1-flash-lite-preview --intents 1,2,3,4,5,6,7,8,9,10,11,12,13 --delay 4.0 --out-prefix live_gemini_
```

### Frontend Build & Playwright (`frontend/`)

```powershell
cd Twiggy-Genie\frontend
npm run build
npx playwright test --reporter=list
```

### Live MCP Inspector CLI Verification

```powershell
$token = (Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}').token

npx @modelcontextprotocol/inspector --cli "http://localhost:8000/mcp" `
  --transport http --header "Authorization: Bearer $token" --method tools/list
```
