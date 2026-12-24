# Checkpoint 03 Report – Authentication and User Management

**Project:** Twiggy Genie (`Twiggy-Genie/`)  
**Checkpoint:** 03 – FastAPI Auth, Argon2id Hashing, JWT Middleware, Token Revocation, Profile Management & `/api/eval/token`  
**Status:** PASSED (OFFLINE AND LIVE MONGODB ATLAS SUITES VERIFIED)

---

## 1. Implemented Components

Reused existing Checkpoint 02 models (`UserDocument`, `UserProfile`, `DietType`, `TokenRevocationDocument`), repositories (`UserRepository`, `TokenRevocationRepository`), and `MongoDatabaseManager` without modifying working database code.

### Files Created / Updated
- **Configuration & Security:**
  - [`backend/requirements.txt`](../backend/requirements.txt) (added `fastapi`, `uvicorn[standard]`, `PyJWT`, `argon2-cffi`, `email-validator`, `httpx`)
  - [`backend/app/core/config.py`](../backend/app/core/config.py) (extended `Settings` with JWT & API settings and `get_jwt_secret()` strength check)
  - [`backend/app/core/exceptions.py`](../backend/app/core/exceptions.py) (`AuthError` hierarchy, `DuplicateEmailError`, `ForbiddenAccessError`)
  - [`backend/app/core/security.py`](../backend/app/core/security.py) (Argon2id password hashing + PyJWT HS256 creation & verification with `sub`, `jti`, `role`, `iat`, `exp`)
- **Schemas & Service Layer:**
  - [`backend/app/schemas/auth.py`](../backend/app/schemas/auth.py), [`backend/app/schemas/user.py`](../backend/app/schemas/user.py)
  - [`backend/app/services/auth_service.py`](../backend/app/services/auth_service.py) (`AuthService` shared for REST and future `/mcp` authentication)
- **FastAPI Routes & App:**
  - [`backend/app/api/dependencies.py`](../backend/app/api/dependencies.py) (`HTTPBearer` extraction + 7-step verification dependency)
  - [`backend/app/api/routes_auth.py`](../backend/app/api/routes_auth.py), [`backend/app/api/routes_profile.py`](../backend/app/api/routes_profile.py), [`backend/app/api/routes_eval.py`](../backend/app/api/routes_eval.py)
  - [`backend/app/main.py`](../backend/app/main.py) (`create_app()` factory, lifespan DB initialization, CORS, exception handlers, `/health`)
- **Tests & Docs:**
  - [`backend/tests/test_auth_api.py`](../backend/tests/test_auth_api.py), [`backend/tests/test_live_auth.py`](../backend/tests/test_live_auth.py)
  - [`README.md`](../README.md), [`docs/API.md`](API.md), [`.env.example`](../.env.example)

---

## 2. Authentication Flow & Security Controls

1. **Password Storage:** Argon2id (`time_cost=2, memory_cost=65536, parallelism=2`) via `argon2-cffi`; `UserPublic` explicitly omits `password_hash`.
2. **JWT Validation (7-Step Pipeline in `AuthService.authenticate_token` & `get_auth_context`):**
   1. Extract Bearer token via `HTTPBearer(auto_error=False)`.
   2. Verify HMAC signature using `JWT_SECRET_KEY` (>= 32 chars, placeholder rejected).
   3. Verify `exp`, `iat`, `sub`, `jti`, and `token_type == "access"`.
   4. Check `TokenRevocationRepository.is_revoked(jti)`.
   5. Resolve user identity strictly from `payload.sub` (never caller-supplied `user_id`).
   6. Load active user from `UserRepository.get_by_id(payload.sub)`.
   7. Reject missing or inactive users with `401 Unauthorized`.
3. **Cross-User Isolation:** `GET /api/me`, `PATCH /api/me`, and `GET /api/users/{target_user_id}` return `403 Forbidden` if a caller passes a `user_id` differing from the authenticated user.
4. **Evaluation Token Endpoint (`POST /api/eval/token`):**
   - Validates `diet` (`veg`, `jain`, `eggetarian`, `nonveg`), `allergens`, `city`, optional `budget`.
   - Creates a fresh unique user (`eval_<hex>`) per request in MongoDB `users` and issues a real signed JWT.
   - Returns strictly `{"token": "..."}` with no extra response fields.
5. **Secret & Git Hygiene:** Verified `.env` is ignored via `git check-ignore -v .env` (`.gitignore:15:.env	.env`), and `.env.example` contains only placeholders.

---

## 3. Actual Execution & Test Results

During live testing, `email-validator 2.4.0` rejected the reserved `.local` TLD in initial test addresses (`422`); synthetic test emails were updated to valid domains (`@example.com` in tests and `@eval.twiggy.app` in `create_eval_token`), then all suites were re-executed cleanly.

| Command | Scope | Result |
| --- | --- | --- |
| `pytest -v -rs -m "not live_db"` | Offline DB models, seeding, repositories + all 16 auth/profile/eval test cases (`mongomock` + `TestClient`) | **18 passed, 4 deselected** (`37.65s`) |
| `pytest -v -rs -m live_db` | Live MongoDB Atlas seeding, `$text` queries, transactional repositories + live `/api/auth/*`, `/api/me`, `/api/users/{id}`, `/api/eval/token`, logout revocation | **4 passed, 18 deselected** (`65.17s`) |

---

## 4. Acceptance Criteria Verification

| Acceptance Criterion | Status |
| --- | --- |
| Registration (`POST /api/auth/register`) & duplicate email `409` rejection | **PASSED** |
| Login (`POST /api/auth/login`) & invalid password `401` rejection | **PASSED** |
| JWT authentication (missing, forged, expired, deleted-user rejection) | **PASSED** |
| Logout & token revocation (`POST /api/auth/logout` + `token_revocations`) | **PASSED** |
| Profile retrieval & partial updates (`GET /api/me`, `PATCH /api/me`) | **PASSED** |
| All four diet profiles (`veg`, `jain`, `eggetarian`, `nonveg`) & allergen persistence | **PASSED** |
| Evaluation token exact contract (`POST /api/eval/token` -> `{"token"}` only) | **PASSED** |
| Every evaluation-token request creates a fresh isolated user | **PASSED** |
| Cross-user access rejected (`403 Forbidden`) | **PASSED** |
| Live MongoDB Atlas & existing database tests pass (`18` offline + `4` live = `22` total) | **PASSED** |
| No secrets exposed & `.env` excluded from Git | **PASSED** |
