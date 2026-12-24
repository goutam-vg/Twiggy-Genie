"""Tests for MCP Streamable HTTP bearer authentication, expiration, and revocation."""

import asyncio
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import Settings
from app.database import CollectionName
from tests.mcp_test_helpers import local_client, open_mcp_session, run_test_uvicorn

TEST_JWT_SECRET = "test-mcp-auth-secret-key-with-64-characters-1234567890abcdef"


@pytest.fixture()
def mcp_settings() -> Settings:
    return Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")


def test_mcp_rejects_missing_invalid_expired_revoked_and_deleted_user_tokens(
    seeded_mock_db, mcp_settings
):
    with run_test_uvicorn(seeded_mock_db, mcp_settings) as base_url:
        with local_client(base_url) as client:
            # 1. Missing bearer token -> 401 on POST and GET /mcp
            no_auth_post = client.post(
                "/mcp",
                headers={"Content-Type": "application/json"},
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            )
            assert no_auth_post.status_code == 401
            assert "bearer" in no_auth_post.headers.get("www-authenticate", "").lower()

            no_auth_get = client.get("/mcp")
            assert no_auth_get.status_code == 401

            # 2. Invalid / forged JWT -> 401
            bad_auth = client.post(
                "/mcp",
                headers={
                    "Authorization": "Bearer invalid.jwt.token",
                    "Content-Type": "application/json",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            )
            assert bad_auth.status_code == 401

            # 3. Expired JWT -> 401
            eval_res = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
            )
            token = eval_res.json()["token"]
            user_id = client.get(
                "/api/me", headers={"Authorization": f"Bearer {token}"}
            ).json()["id"]

            past = datetime.now(timezone.utc) - timedelta(minutes=10)
            expired_token = jwt.encode(
                {
                    "sub": user_id,
                    "jti": "expired_jti",
                    "role": "eval",
                    "token_type": "access",
                    "iat": int((past - timedelta(minutes=5)).timestamp()),
                    "exp": int(past.timestamp()),
                },
                TEST_JWT_SECRET,
                algorithm="HS256",
            )
            expired_res = client.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {expired_token}",
                    "Content-Type": "application/json",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            )
            assert expired_res.status_code == 401

            # 4. Valid /api/eval/token works with /mcp, then immediate revocation blocks subsequent /mcp calls
            async def _verify_and_revoke():
                async with open_mcp_session(base_url, token) as (session, _, get_session_id):
                    res = await session.call_tool("view_cart", {})
                    assert not res.isError
                    session_id = get_session_id()
                    assert session_id is not None

                    # Revoke token via REST logout while MCP session is open
                    logout = client.post(
                        "/api/auth/logout",
                        headers={"Authorization": f"Bearer {token}"},
                    )
                    assert logout.status_code == 200

                    # Next HTTP request to /mcp with the revoked token must return 401
                    revoked_http = client.post(
                        "/mcp",
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json",
                            "Mcp-Session-Id": session_id,
                        },
                        json={"jsonrpc": "2.0", "id": 99, "method": "tools/list"},
                    )
                    assert revoked_http.status_code == 401

            asyncio.run(_verify_and_revoke())

            # 5. Deleted user token rejected with 401
            token2 = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
            ).json()["token"]
            uid2 = client.get(
                "/api/me", headers={"Authorization": f"Bearer {token2}"}
            ).json()["id"]
            seeded_mock_db[CollectionName.USERS.value].delete_one({"id": uid2})
            deleted_res = client.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {token2}",
                    "Content-Type": "application/json",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            )
            assert deleted_res.status_code == 401
