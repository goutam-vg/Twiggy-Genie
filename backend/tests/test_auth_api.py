"""Comprehensive offline tests for authentication, JWT security, profile, and /api/eval/token."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import jwt
import pytest

from app.core.config import Settings
from app.database import CollectionName
from app.main import create_app

TEST_JWT_SECRET = "test-only-super-secret-signing-key-with-64-characters-1234567890"


@pytest.fixture()
def auth_settings() -> Settings:
    """Provide isolated test settings without reading host environment secrets."""
    return Settings(
        jwt_secret_key=TEST_JWT_SECRET,
        jwt_algorithm="HS256",
        access_token_expire_minutes=60,
        eval_token_expire_minutes=60,
    )


@pytest.fixture()
def client(mock_db, auth_settings):
    """Provide FastAPI TestClient backed by isolated mongomock DB."""
    app = create_app(db=mock_db, settings=auth_settings)
    with TestClient(app) as test_client:
        yield test_client


def _register_user(client: TestClient, email: str = "alice@example.com", **overrides):
    payload = {
        "name": "Alice Rao",
        "email": email,
        "password": "StrongPassword123!",
        "city": "Bengaluru",
        "address": "12 MG Road, Bengaluru",
        "diet": "veg",
        "allergens": ["Peanut", "Tree_Nut"],
        "budget": 500,
        "latitude": 12.9716,
        "longitude": 77.5946,
    }
    payload.update(overrides)
    return client.post("/api/auth/register", json=payload)


def test_register_login_and_password_hashing(client, mock_db):
    res = _register_user(client)
    assert res.status_code == 201
    body = res.json()
    assert body["token_type"] == "bearer"
    assert "token" in body and len(body["token"]) > 20
    assert "password_hash" not in body["user"]
    assert "password" not in body["user"]
    assert body["user"]["email"] == "alice@example.com"
    assert body["user"]["profile"]["allergens"] == ["peanut", "tree_nut"]
    assert body["user"]["profile"]["has_exact_coordinates"] is True

    # Verify Argon2id hash stored in MongoDB (never plaintext).
    raw_doc = mock_db[CollectionName.USERS.value].find_one({"email": "alice@example.com"})
    assert raw_doc is not None
    assert raw_doc["password_hash"].startswith("$argon2id$")
    assert raw_doc["password_hash"] != "StrongPassword123!"

    # Duplicate email (including mixed-case) must be rejected with 409.
    dup = _register_user(client, email="ALICE@Example.com")
    assert dup.status_code == 409

    # Login with valid credentials succeeds.
    login_ok = client.post(
        "/api/auth/login",
        json={"email": "ALICE@Example.com", "password": "StrongPassword123!"},
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["user"]["id"] == body["user"]["id"]

    # Incorrect password and unknown email must be rejected with 401.
    bad_pw = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword999"},
    )
    assert bad_pw.status_code == 401
    bad_user = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPassword123!"},
    )
    assert bad_user.status_code == 401


def test_missing_invalid_expired_revoked_and_deleted_user_tokens(client, mock_db, auth_settings):
    reg = _register_user(client)
    token = reg.json()["token"]
    user_id = reg.json()["user"]["id"]

    # Missing or malformed bearer header -> 401
    assert client.get("/api/me").status_code == 401
    assert client.patch("/api/me", json={"city": "Pune"}).status_code == 401
    assert client.post("/api/auth/logout").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Basic abc"}).status_code == 401

    # Invalid / tampered JWT -> 401
    assert client.get("/api/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    forged = jwt.encode(
        {
            "sub": user_id,
            "jti": "jti_forged",
            "role": "user",
            "token_type": "access",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
        },
        "wrong-secret-key-that-does-not-match-32-chars",
        algorithm="HS256",
    )
    assert client.get("/api/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    # Expired JWT -> 401
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    expired = jwt.encode(
        {
            "sub": user_id,
            "jti": "jti_expired",
            "role": "user",
            "token_type": "access",
            "iat": int((past - timedelta(minutes=10)).timestamp()),
            "exp": int(past.timestamp()),
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    expired_res = client.get("/api/me", headers={"Authorization": f"Bearer {expired}"})
    assert expired_res.status_code == 401
    assert "expired" in expired_res.json()["detail"].lower()

    # Valid token works before logout.
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    # Logout revokes token in `token_revocations`.
    logout_res = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout_res.status_code == 200
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    # Fresh login token rejected if user is deleted or deactivated.
    token_2 = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    ).json()["token"]
    mock_db[CollectionName.USERS.value].delete_one({"id": user_id})
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token_2}"}).status_code == 401


def test_profile_retrieval_updates_allergens_diets_and_cross_user_prevention(client):
    user_a = _register_user(client, email="usera@example.com", diet="veg", allergens=["Peanut"])
    user_b = _register_user(client, email="userb@example.com", diet="jain", allergens=["Dairy"])
    token_a = user_a.json()["token"]
    id_a = user_a.json()["user"]["id"]
    token_b = user_b.json()["token"]
    id_b = user_b.json()["user"]["id"]

    # Retrieve own profile
    me_a = client.get("/api/me", headers={"Authorization": f"Bearer {token_a}"})
    assert me_a.status_code == 200
    assert me_a.json()["id"] == id_a
    assert me_a.json()["profile"]["allergens"] == ["peanut"]

    # Cross-user access attempts must be rejected with 403
    assert (
        client.get(f"/api/me?user_id={id_b}", headers={"Authorization": f"Bearer {token_a}"}).status_code
        == 403
    )
    assert (
        client.get(f"/api/users/{id_b}", headers={"Authorization": f"Bearer {token_a}"}).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/me",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"user_id": id_b, "city": "Delhi"},
        ).status_code
        == 403
    )
    # Verify User B's profile remained untouched
    me_b = client.get("/api/me", headers={"Authorization": f"Bearer {token_b}"})
    assert me_b.json()["profile"]["city"] == "Bengaluru"
    assert me_b.json()["profile"]["diet"] == "jain"

    # Update all four supported diet profiles and verify allergen persistence
    for diet_val in ("veg", "jain", "eggetarian", "nonveg"):
        patch_res = client.patch(
            "/api/me",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"diet": diet_val, "allergens": ["Soy", "GLUTEN", "soy"]},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["profile"]["diet"] == diet_val
        assert patch_res.json()["profile"]["allergens"] == ["soy", "gluten"]

    # Invalid diet rejected
    assert (
        client.patch(
            "/api/me",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"diet": "vegan"},
        ).status_code
        == 422
    )

    # Partial update for city, address, coordinates, and budget preserves allergens & diet
    coord_res = client.patch(
        "/api/me",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "city": "Pune",
            "address": "FC Road, Pune",
            "latitude": 18.5204,
            "longitude": 73.8567,
            "budget": 750,
        },
    )
    assert coord_res.status_code == 200
    prof = coord_res.json()["profile"]
    assert prof["city"] == "Pune"
    assert prof["delivery_address"] == "FC Road, Pune"
    assert prof["delivery_lat"] == 18.5204
    assert prof["delivery_lng"] == 73.8567
    assert prof["has_exact_coordinates"] is True
    assert prof["default_budget"] == 750
    assert prof["diet"] == "nonveg"
    assert prof["allergens"] == ["soy", "gluten"]


def test_eval_token_contract_fresh_users_and_protected_access(client, mock_db):
    payload = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 500,
    }
    res1 = client.post("/api/eval/token", json=payload)
    res2 = client.post("/api/eval/token", json=payload)

    assert res1.status_code == 200
    assert res2.status_code == 200

    body1 = res1.json()
    body2 = res2.json()
    # Exact response contract: only `token` key
    assert list(body1.keys()) == ["token"]
    assert list(body2.keys()) == ["token"]
    assert body1["token"] != body2["token"]

    # Verify fresh distinct user created per request & token works on protected endpoints
    me1 = client.get("/api/me", headers={"Authorization": f"Bearer {body1['token']}"})
    me2 = client.get("/api/me", headers={"Authorization": f"Bearer {body2['token']}"})
    assert me1.status_code == 200
    assert me2.status_code == 200
    assert me1.json()["id"] != me2.json()["id"]
    assert me1.json()["role"] == "eval"
    assert me1.json()["profile"]["city"] == "Bengaluru"
    assert me1.json()["profile"]["diet"] == "veg"
    assert me1.json()["profile"]["allergens"] == ["peanut"]
    assert me1.json()["profile"]["default_budget"] == 500
    assert me1.json()["profile"]["has_exact_coordinates"] is False

    # Omitting optional budget/allergens works for intents without budget
    for diet_val in ("veg", "jain", "eggetarian", "nonveg"):
        r = client.post("/api/eval/token", json={"diet": diet_val, "allergens": [], "city": "Mumbai"})
        assert r.status_code == 200
        assert list(r.json().keys()) == ["token"]

    # Logout revokes eval token cleanly
    assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {body1['token']}"}).status_code == 200
    assert client.get("/api/me", headers={"Authorization": f"Bearer {body1['token']}"}).status_code == 401
    # User 2's token remains unaffected
    assert client.get("/api/me", headers={"Authorization": f"Bearer {body2['token']}"}).status_code == 200
    assert mock_db[CollectionName.USERS.value].count_documents({"role": "eval"}) == 6


def test_weak_or_missing_jwt_secret_rejected():
    weak_settings = Settings(jwt_secret_key="replace-with-a-64-char-random-hex-secret")
    assert weak_settings.has_jwt_secret() is False
    with pytest.raises(ValueError):
        weak_settings.get_jwt_secret()


def test_forgot_and_reset_password_flow(client, mock_db):
    reg = _register_user(client, email="resetter@example.com", password="OldPassword123!")
    assert reg.status_code == 201

    # Non-existent email returns generic 200 without leaking account status or issuing token
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert unknown.json()["preview_reset_token"] is None

    # Existing user receives preview_reset_token in non-production app_env
    req = client.post("/api/auth/forgot-password", json={"email": "Resetter@Example.com"})
    assert req.status_code == 200
    raw_token = req.json()["preview_reset_token"]
    assert isinstance(raw_token, str) and len(raw_token) >= 24

    # Invalid token rejected
    bad_reset = client.post(
        "/api/auth/reset-password",
        json={"token": "invalid-reset-token-1234567890", "new_password": "NewPassword456!"},
    )
    assert bad_reset.status_code == 400

    # Valid token updates password via Argon2id
    ok_reset = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewPassword456!"},
    )
    assert ok_reset.status_code == 200

    # Reusing single-use token is rejected
    replay = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherPassword789!"},
    )
    assert replay.status_code == 400

    # Old password fails; new password logs in cleanly
    old_login = client.post(
        "/api/auth/login",
        json={"email": "resetter@example.com", "password": "OldPassword123!"},
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/auth/login",
        json={"email": "resetter@example.com", "password": "NewPassword456!"},
    )
    assert new_login.status_code == 200

    # Production environment never includes preview_reset_token in HTTP response
    prod_settings = Settings(
        app_env="production",
        jwt_secret_key="prod-test-secret-key-with-64-characters-1234567890abcdefghij",
    )
    prod_app = create_app(db=mock_db, settings=prod_settings)
    with TestClient(prod_app) as prod_client:
        prod_req = prod_client.post(
            "/api/auth/forgot-password",
            json={"email": "resetter@example.com"},
        )
        assert prod_req.status_code == 200
        assert prod_req.json()["preview_reset_token"] is None
