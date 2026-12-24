# Twiggy Genie — Login Page Redesign & Password Reset Report

## 1. Visual Alignment with Reference Design

The authentication screens have been redesigned to recreate the uploaded split-screen food-delivery login experience while keeping the existing **FastAPI**, **MongoDB Atlas**, **MCP (`/mcp`)**, and **Genie AI** stack intact.

| Reference Element | Implemented Result | Source File |
| --- | --- | --- |
| 50/50 split-screen desktop composition | Responsive `md:grid-cols-2` layout (`min-h-screen`), zero browser/laptop chrome, zero selection outline | [AuthSplitLayout.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/components/layout/AuthSplitLayout.tsx) |
| Warm wooden tabletop food photography | Custom-generated editorial food photography (artisan bread, naan, cherry tomatoes, olive oil, curry, biryani) filling the rounded left container (`object-cover`) | [login-hero-food.jpg](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/assets/login-hero-food.jpg) |
| Top brand mark over photo | Golden-cream `Twiggy-Genie` label positioned top-right inside the hero frame (`#FFE390`) | [AuthSplitLayout.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/components/layout/AuthSplitLayout.tsx) |
| Bottom orange gradient & copy stack | Warm orange gradient overlay with white copy: `"Fresh food, fast."`, bold `"Your favourite food"`, and double-circle arrow pill `"Delivered hot, right to your door."` | [AuthSplitLayout.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/components/layout/AuthSplitLayout.tsx) |
| Right-hand form surface & palette | Crisp white background with top-right radial peach/coral glow (`#F47745` at 24% fade), `#252525` primary labels, `#777777` muted text, `#F47745` / `#E96A32` primary CTA | [LoginPage.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/pages/LoginPage.tsx) |
| Typography | `Poppins` headings & `Plus Jakarta Sans` body loaded cleanly | [index.html](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/index.html), [index.css](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/index.css) |
| Friendly non-technical errors | Error banner stays hidden on initial load; shows human-readable messages only after a validation failure, session expiry, or failed login response (never exposes `JWT`, `MCP`, or raw API error codes) | [LoginPage.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/pages/LoginPage.tsx) |
| Responsive mobile layout | Stacked rounded food card above full-width form on narrow screens (`390x844`), zero horizontal scrolling | [09_login_mobile.png](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/test-results/screenshots/09_login_mobile.png) |

---

## 2. Deliberate Security & Feature Alignment Decisions

- **No Fake Google Sign-In Button:** Google OAuth is not configured on the FastAPI backend (`routes_auth.py` and `.env`). Rather than rendering a non-functional social button, the login form provides clean email/password authentication plus account creation and password reset links.
- **No Misleading "Keep me signed in" Checkbox:** The application stores short-lived bearer JWTs strictly per tab in `sessionStorage` (`twiggy_genie_session_v1`, zero `localStorage`) so credentials never persist across browser restarts. Omitting a persistent checkbox avoids misleading the user while keeping `"Forgot password?"` cleanly right-aligned.
- **Real Forgot Password & Password Reset Flow (Non-Enumerating & Single-Use):**
  - `POST /api/auth/forgot-password`: Issues a cryptographically random 32-byte URL-safe token (`secrets.token_urlsafe(32)`), stores only its **SHA-256 hash** (`password_reset_hash`) and 15-minute expiry (`password_reset_expires_at`) on `UserDocument`, and always returns HTTP `200` with a generic confirmation message so email existence is never leaked. In non-production (`app_env != "production"`), active non-`eval` accounts include `preview_reset_token` so evaluators and local UI users can complete the reset flow without an SMTP relay; in `production`, `preview_reset_token` is always `None`.
  - `POST /api/auth/reset-password`: Atomically consumes the unexpired token (`find_one_and_update` checking `password_reset_expires_at > now` and `is_active: True`), updates `password_hash` using **Argon2id**, and `$unset`s `password_reset_hash` / `password_reset_expires_at` so replay is impossible. Invalid, expired, or reused tokens return HTTP `400`.
  - **UI Screens:** `/forgot-password` ([ForgotPasswordPage.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/pages/ForgotPasswordPage.tsx)) provides email entry, confirmation card, and verified reset link continuation; `/reset-password` ([ResetPasswordPage.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/pages/ResetPasswordPage.tsx)) provides new/confirm password inputs with visibility toggles (`Eye` / `EyeOff`) and confirmation state linking back to `/login`.
  - **Logout Race Fix:** Awaits server token revocation in `AuthContext.logout()` / `Navbar.handleLogout()` and guards `handleUnauthorized` with `tokenRef.current` so navigating to `/forgot-password` or `/login` immediately after logout never triggers a spurious session-expired banner or route bounce.

---

## 3. Files Created & Modified

### Backend
- [backend/app/models/user.py](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/backend/app/models/user.py) — nullable `password_reset_hash` & `password_reset_expires_at` fields on `UserDocument`
- [backend/app/schemas/auth.py](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/backend/app/schemas/auth.py) & [backend/app/schemas/__init__.py](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/backend/app/schemas/__init__.py) — `ForgotPasswordRequest`, `ForgotPasswordResponse`, `ResetPasswordRequest`, `ResetPasswordResponse`
- [backend/app/repositories/user_repo.py](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/backend/app/repositories/user_repo.py) — `set_password_reset()` and atomic single-use `consume_password_reset()`
- [backend/app/services/auth_service.py](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/backend/app/services/auth_service.py) — `request_password_reset()` and `reset_password()`
- [backend/app/api/routes_auth.py](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/backend/app/api/routes_auth.py) — `POST /api/auth/forgot-password` and `POST /api/auth/reset-password`
- [backend/tests/test_auth_api.py](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/backend/tests/test_auth_api.py) — `test_forgot_and_reset_password_flow`

### Frontend
- [frontend/src/assets/login-hero-food.jpg](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/assets/login-hero-food.jpg) — bespoke editorial food photography asset
- [frontend/src/components/layout/AuthSplitLayout.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/components/layout/AuthSplitLayout.tsx) — reusable 50/50 responsive food-hero split shell
- [frontend/src/pages/LoginPage.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/pages/LoginPage.tsx) — redesigned login screen matching reference typography, spacing, password toggle, and error sanitization
- [frontend/src/pages/ForgotPasswordPage.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/pages/ForgotPasswordPage.tsx) — request reset & email confirmation screen
- [frontend/src/pages/ResetPasswordPage.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/pages/ResetPasswordPage.tsx) — set/confirm new password & success screen
- [frontend/src/App.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/App.tsx) — added public routes `/forgot-password` and `/reset-password`
- [frontend/src/context/AuthContext.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/context/AuthContext.tsx) & [frontend/src/components/layout/Navbar.tsx](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/components/layout/Navbar.tsx) — clean async logout sequencing and post-logout navigation stability
- [frontend/src/types/api.ts](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/types/api.ts) & [frontend/src/services/api.ts](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/services/api.ts) — `forgotPasswordApi` and `resetPasswordApi`
- [frontend/index.html](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/index.html) & [frontend/src/index.css](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/src/index.css) — `Poppins` / `Plus Jakarta Sans` font configuration and `#FFF8F0` / `#252525` styling
- [frontend/tests/twiggy.spec.ts](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/tests/twiggy.spec.ts) — Test 4 covering desktop/mobile login visuals, zero fake Google button, password toggle, friendly errors, and full Forgot/Reset Password -> Re-login flow

---

## 4. Verification Screenshots

Saved in [frontend/test-results/screenshots/](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/test-results/screenshots/):

- Desktop split-screen login (`1366x840`): [08_login_desktop.png](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/test-results/screenshots/08_login_desktop.png)
- Mobile responsive stacked login (`390x844`): [09_login_mobile.png](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/test-results/screenshots/09_login_mobile.png)
- Forgot-password confirmation screen: [10_forgot_confirmation.png](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/test-results/screenshots/10_forgot_confirmation.png)
- Password reset success screen: [11_reset_success.png](file:///D:/Desktop/Twiggy%20Genie/Twiggy-Genie/frontend/test-results/screenshots/11_reset_success.png)

---

## 5. Observed Build & Test Results

- **Production Frontend Build (`npm run build` / `tsc -b && vite build`):** Passed (`✓ 1789 modules transformed`, `✓ built in 8.38s`, exit `0`).
- **Playwright Chromium E2E (`npx playwright test --reporter=list` with `NO_PROXY=127.0.0.1,localhost`):** All 4 E2E specs (`ok 1` `23.6s`, `ok 2` `16.2s`, `ok 3` `8.7s`, `ok 4` `6.6s`) passed (prior clean exit `4 passed (43.0s)`; in this final sandboxed run all 4 specs passed cleanly before the Windows background `webServer` teardown was cancelled).
- **Backend Auth Test Suite (`pytest -v tests/test_auth_api.py`):** `6 passed` in `5.39s` (covering registration, token revocation, profile isolation, `/api/eval/token`, JWT secret validation, and `test_forgot_and_reset_password_flow`).
- **Full Backend Pytest Offline Suite (`pytest -v -rs -m "not live_db and not live_llm"`):** `71 passed, 11 deselected` (10 live Atlas + 1 opt-in live LLM deselected).
- **Full Backend Pytest Live MongoDB Atlas (`pytest -v -rs -m live_db`):** `10 passed, 72 deselected` (`91.55s`). *(The 1 opt-in `live_llm` test was not re-run during this authentication UI pass as zero agent/LLM code changed.)*
