"""Live MongoDB Atlas integration tests for Checkpoint 03 auth & user management."""

import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.database import CollectionName
from app.main import create_app


@pytest.mark.live_db
def test_live_atlas_auth_register_login_profile_eval_and_logout(live_db_manager):
    """End-to-end live Atlas test across register, login, /api/me, /api/eval/token, logout."""
    settings = get_settings()
    if not settings.has_jwt_secret():
        pytest.skip("JWT_SECRET_KEY is not configured in .env.")

    db = live_db_manager.get_database()
    app = create_app(db=db, settings=settings)

    suffix = uuid.uuid4().hex[:12]
    email_a = f"live_auth_a_{suffix}@example.com"
    email_b = f"live_auth_b_{suffix}@example.com"
    created_user_ids = []

    try:
        with TestClient(app) as client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            # 1. Register user A & user B
            reg_a = client.post(
                "/api/auth/register",
                json={
                    "name": "Live User A",
                    "email": email_a,
                    "password": "AtlasPassword123!",
                    "city": "Bengaluru",
                    "address": "Indiranagar",
                    "diet": "veg",
                    "allergens": ["Peanut"],
                    "budget": 600,
                },
            )
            assert reg_a.status_code == 201
            id_a = reg_a.json()["user"]["id"]
            token_a = reg_a.json()["token"]
            created_user_ids.append(id_a)

            # Duplicate email rejected
            dup = client.post(
                "/api/auth/register",
                json={
                    "name": "Duplicate",
                    "email": email_a.upper(),
                    "password": "AtlasPassword123!",
                    "city": "Bengaluru",
                },
            )
            assert dup.status_code == 409

            reg_b = client.post(
                "/api/auth/register",
                json={
                    "name": "Live User B",
                    "email": email_b,
                    "password": "AtlasPassword123!",
                    "city": "Mumbai",
                    "diet": "jain",
                },
            )
            assert reg_b.status_code == 201
            id_b = reg_b.json()["user"]["id"]
            created_user_ids.append(id_b)

            # 2. Login check & wrong password rejection
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": email_a, "password": "WrongPassword"},
                ).status_code
                == 401
            )
            login_a = client.post(
                "/api/auth/login",
                json={"email": email_a, "password": "AtlasPassword123!"},
            )
            assert login_a.status_code == 200
            login_token_a = login_a.json()["token"]

            # 3. Profile read, update, and cross-user isolation
            assert (
                client.get(
                    f"/api/users/{id_b}",
                    headers={"Authorization": f"Bearer {login_token_a}"},
                ).status_code
                == 403
            )
            patched = client.patch(
                "/api/me",
                headers={"Authorization": f"Bearer {login_token_a}"},
                json={"diet": "eggetarian", "allergens": ["soy", "dairy"], "budget": 800},
            )
            assert patched.status_code == 200
            assert patched.json()["profile"]["diet"] == "eggetarian"
            assert patched.json()["profile"]["allergens"] == ["soy", "dairy"]

            # 4. Eval token contract on live Atlas
            eval_res = client.post(
                "/api/eval/token",
                json={
                    "diet": "veg",
                    "allergens": ["peanut"],
                    "city": "Bengaluru",
                    "budget": 500,
                },
            )
            assert eval_res.status_code == 200
            assert list(eval_res.json().keys()) == ["token"]
            eval_token = eval_res.json()["token"]
            eval_me = client.get("/api/me", headers={"Authorization": f"Bearer {eval_token}"})
            assert eval_me.status_code == 200
            created_user_ids.append(eval_me.json()["id"])

            # 5. Logout & revocation enforcement on live Atlas
            assert (
                client.post(
                    "/api/auth/logout",
                    headers={"Authorization": f"Bearer {token_a}"},
                ).status_code
                == 200
            )
            assert (
                client.get("/api/me", headers={"Authorization": f"Bearer {token_a}"}).status_code
                == 401
            )
            # Separate login token remains valid until revoked
            assert (
                client.get(
                    "/api/me", headers={"Authorization": f"Bearer {login_token_a}"}
                ).status_code
                == 200
            )
    finally:
        if created_user_ids:
            db[CollectionName.USERS.value].delete_many({"id": {"$in": created_user_ids}})
            db[CollectionName.TOKEN_REVOCATIONS.value].delete_many(
                {"user_id": {"$in": created_user_ids}}
            )
