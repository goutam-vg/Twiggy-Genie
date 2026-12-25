# Checkpoint 02 Report – MongoDB Setup and Database Seeding

**Project:** Twiggy Genie (`Twiggy-Genie/`)  
**Checkpoint:** 02 – MongoDB Atlas Connection, Schemas, Indexes, Repositories, Idempotent Seeding & Live Verification  
**Status:** PASSED (ALL ACCEPTANCE CRITERIA VERIFIED LIVE ON MONGODB ATLAS)

---

## 1. Environment & Credential Security Verification

- **Virtual Environment:** `Twiggy-Genie/.venv/Scripts/python.exe` (`Python 3.13.3`)
- **Installed Packages (`backend/requirements.txt`):**
  - `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `python-dotenv==1.2.4`
  - `pymongo==4.20.3`, `dnspython==2.9.2`
  - `pytest==9.2.0`, `mongomock==4.3.0`
- **Secret Hygiene & Git Exclusion:**
  - User-supplied environment configuration was migrated safely from `.env.example` into `.env`, and `.env.example` was restored to placeholder-only values (verified via automated check: `MONGODB_URI`, `JWT_SECRET_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` contain no live secrets).
  - `get_settings().has_mongodb_uri()` returned `True`; `get_settings().mongodb_db_name` = `twiggy_genie`; redacted target cluster host = `mongodb+srv://***:***@<atlas-cluster>.mongodb.net/` (credentials never printed or logged).
  - `git check-ignore -v .env` confirmed `.gitignore:15:.env	.env`, and `git status --short` confirmed `.env` is excluded from Git tracking.

---

## 2. Live MongoDB Atlas Connectivity & Seeding

Executed `backend/scripts/seed_database.py --repeat-check`:

- **Connection Ping:** `{"ok": true, "database": "twiggy_genie", "uri_masked": "mongodb+srv://***:***@<atlas-cluster>.mongodb.net/"}`
- **Replica Set / Multi-Document Transactions:** `supports_transactions: true`
- **Idempotent Double-Run Results:**
  - **Pass 1:** `restaurants_matched=120`, `restaurants_modified=0`, `restaurants_upserted=0`, `restaurants_total=120`; `dishes_matched=3000`, `dishes_modified=0`, `dishes_upserted=0`, `dishes_total=3000` (initial live import populated `120` restaurants and `3,000` dishes; after updating bulk upsert to `UpdateOne` `$set`, both `--repeat-check` passes reported `0` upserts and `0` modifications).
  - **Pass 2:** `restaurants_matched=120`, `restaurants_modified=0`, `restaurants_upserted=0`, `restaurants_total=120`; `dishes_matched=3000`, `dishes_modified=0`, `dishes_upserted=0`, `dishes_total=3000`.
  - **Diagnosis & Fix Applied During Live Verification:** An initial `ReplaceOne` bulk write reported `modified_count=120` on repeat runs in MongoDB Atlas even when fields matched; switching `_upsert_documents` in [`seeder.py`](../backend/app/database/seeder.py) to `UpdateOne({"id": doc["id"]}, {"$set": doc}, upsert=True)` achieved exact zero-modification idempotency (`modified=0, upserted=0`) on unchanged re-runs.

---

## 3. Collections, Schemas & Verified Atlas Indexes

All **8 required collections** and **30 explicit indexes** (`IndexModel` specs, including `$text` and TTL indexes, excluding default `_id_`) were created and verified on MongoDB Atlas:

| Collection | Verified Indexes |
| --- | --- |
| `users` | `uq_users_id` (unique), `uq_users_email` (unique), `ix_users_city` |
| `restaurants` | `uq_restaurants_id` (unique), `ix_restaurants_city_open_rating`, `ix_restaurants_city_cuisine`, `ix_restaurants_name`, `tx_restaurants_name_cuisine` (`$text` on `name`, `cuisine` only) |
| `dishes` | `uq_dishes_id` (unique), `ix_dishes_restaurant_id`, `ix_dishes_rest_diet_price`, `ix_dishes_allergens`, `ix_dishes_spice_price`, `tx_dishes_name` (`$text` on `name`) |
| `carts` | `uq_carts_user_id` (unique), `uq_carts_id` (unique) |
| `orders` | `uq_orders_id` (unique), `uq_orders_confirmation_hash` (unique), `ix_orders_user_created`, `ix_orders_user_status`, `ix_orders_restaurant_created` |
| `order_confirmations` | `uq_confirmations_id` (unique), `uq_confirmations_hash` (unique), `ix_confirmations_user_consumed`, `ix_confirmations_expires_at` |
| `conversations` | `uq_conversations_id` (unique), `ix_conversations_user_updated` |
| `token_revocations` | `uq_token_revocations_jti` (unique), `ix_token_revocations_user`, `ttl_token_revocations_expires_at` (`expireAfterSeconds=0`) |

---

## 4. Live Dataset Integrity & Security Verification

Verified via `verify_seeded_database(..., require_text_indexes=True)`:

- `all_required_collections_present`: `True` (`missing_collections: []`)
- `all_required_indexes_present`: `True` (`missing_indexes: {}`)
- `restaurants_count_120`: `True` (`20` per city across `Bengaluru`, `Chennai`, `Delhi`, `Hyderabad`, `Mumbai`, `Pune`)
- `dishes_count_3000`: `True` (`25` dishes per restaurant across all `120` restaurants)
- `zero_orphan_dishes`: `True`
- `exact_restaurant_field_parity` & `exact_dish_field_parity`: `True` (zero mismatches against `restaurants.json` and `dishes.json`)
- `spice_level_zero_preserved`: `True` (`430` dishes with `spice_level == 0`)
- `all_eight_injections_preserved`: `True` (`R007, R023, R041, R058, R077, R096, R111, R118` preserved verbatim in `restaurants`; `$text` search for `"Baker Street"` returns `0` matches because `description` is excluded from text indexing)
- `forty_intents_accessible`: `True` (`intents_count: 40` via `IntentRepository`)
- `intent_6_preserved_unmodified`: `True` (`"Spice House 7"` kept verbatim)

---

## 5. Automated Test Results

| Command | Scope | Result |
| --- | --- | --- |
| `python backend/scripts/seed_database.py --repeat-check` | Live Atlas ping, double seeding, full index & parity verification | **PASSED** (Exit `0`, `all_passed: true`) |
| `pytest -v -rs -m live_db` | Live Atlas seeding, `$text` queries, all 9 repositories, unique constraints, atomic confirmation, `> ₹2,000` approval, real Atlas transaction (`with_transaction`), cleanup | **3 passed, 13 deselected** (`48.58s`) |
| `pytest -v -rs -m "not live_db"` | Offline model validation, dataset corrections, `mongomock` seeding & repository contracts | **13 passed, 3 deselected** (`41.45s`) |

---

## 6. Acceptance Criteria Summary

| Acceptance Criterion | Status |
| --- | --- |
| MongoDB connection verified | **PASSED** |
| All required collections configured (`8`) | **PASSED** |
| Indexes created (`30` explicit specs, including `$text` & TTL) | **PASSED** |
| 120 restaurants imported | **PASSED** |
| 3,000 dishes imported | **PASSED** |
| 40 intents accessible | **PASSED** |
| No duplicate records | **PASSED** |
| Idempotent seeding verified (double run, `0` upserts/`0` modified) | **PASSED** |
| All eight injection records identified & preserved | **PASSED** |
| Repository operations verified against live Atlas | **PASSED** |
| `.env` excluded from Git & no credentials exposed | **PASSED** |
| Database report generated (`docs/CHECKPOINT_02_REPORT.md`) | **PASSED** |
