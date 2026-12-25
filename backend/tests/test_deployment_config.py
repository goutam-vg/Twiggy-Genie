"""Deployment configuration and Render/Vercel preflight verification tests."""

import json
from pathlib import Path
from types import SimpleNamespace

from app.api.routes_genie import _resolve_internal_targets
from app.core.config import PROJECT_ROOT, Settings
from tests.mcp_test_helpers import local_client, run_test_uvicorn


def test_render_yaml_and_dockerfile_configuration():
    render_yaml = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "dockerfilePath: ./backend/Dockerfile" in render_yaml
    assert "dockerContext: ." in render_yaml
    assert "healthCheckPath: /health" in render_yaml
    for env_key in (
        "APP_ENV",
        "MONGODB_URI",
        "MONGODB_DB_NAME",
        "JWT_SECRET_KEY",
        "LLM_PROVIDER",
        "LLM_MODEL",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "CORS_ORIGINS",
        "FRONTEND_ORIGIN",
        "MCP_SERVER_URL",
        "MCP_ISSUER_URL",
        "MCP_RESOURCE_SERVER_URL",
        "MCP_ALLOWED_HOSTS",
        "MCP_ALLOWED_ORIGINS",
    ):
        assert f"key: {env_key}" in render_yaml

    assert "twiggy-genie-backend-m955.onrender.com" in render_yaml
    assert "twiggy-genie-backend-m955.onrender.com:*" in render_yaml

    # Verify render.yaml production CORS_ORIGINS & MCP_ALLOWED_ORIGINS keep production origins only
    import re

    cors_match = re.search(r"key:\s*CORS_ORIGINS\s*\r?\n\s*value:\s*([^\r\n]+)", render_yaml)
    mcp_origins_match = re.search(r"key:\s*MCP_ALLOWED_ORIGINS\s*\r?\n\s*value:\s*([^\r\n]+)", render_yaml)
    assert cors_match is not None and mcp_origins_match is not None
    prod_cors = cors_match.group(1).strip()
    prod_mcp_origins = mcp_origins_match.group(1).strip()
    assert prod_cors == "https://twiggy-genie-frontend-kappa.vercel.app"
    assert "https://twiggy-genie-frontend-kappa.vercel.app" in prod_mcp_origins
    for disallowed_dev in ("localhost", "127.0.0.1", "*"):
        assert disallowed_dev not in prod_cors
        assert disallowed_dev not in prod_mcp_origins

    dockerfile = (PROJECT_ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY backend /app/backend" in dockerfile
    assert "COPY data/twiggy_genie_v1 /app/data/twiggy_genie_v1" in dockerfile
    assert "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}" in dockerfile
    assert "--proxy-headers" in dockerfile
    assert "--forwarded-allow-ips" in dockerfile

    vercel_cfg = json.loads((PROJECT_ROOT / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    assert vercel_cfg["buildCommand"] == "npm run build"
    assert vercel_cfg["outputDirectory"] == "dist"
    assert {"source": "/(.*)", "destination": "/index.html"} in vercel_cfg["rewrites"]


def test_production_cors_origin_normalization_and_genie_target_resolution(seeded_mock_db):
    default_settings = Settings(
        _env_file=None,
        jwt_secret_key="default-check-jwt-secret-key-with-more-than-32-chars",
    )
    assert "twiggy-genie-backend-m955.onrender.com" in default_settings.mcp_allowed_hosts_list
    assert "twiggy-genie-backend-m955.onrender.com:*" in default_settings.mcp_allowed_hosts_list
    assert "127.0.0.1:*" in default_settings.mcp_allowed_hosts_list
    assert "localhost:*" in default_settings.mcp_allowed_hosts_list
    assert "http://localhost:5173" in default_settings.cors_origins_list
    assert "http://127.0.0.1:5173" in default_settings.cors_origins_list
    assert "https://twiggy-genie-frontend-kappa.vercel.app" in default_settings.cors_origins_list
    assert "http://localhost:5173" in default_settings.mcp_allowed_origins_list
    assert "http://127.0.0.1:5173" in default_settings.mcp_allowed_origins_list
    assert "https://twiggy-genie-frontend-kappa.vercel.app" in default_settings.mcp_allowed_origins_list
    assert "https://*" not in default_settings.mcp_allowed_origins_list

    # Test real CORS preflight across dev loopback variants & production Vercel domain (no wildcard)
    from app.main import create_app
    from fastapi.testclient import TestClient

    default_app = create_app(db=seeded_mock_db, settings=default_settings)
    with TestClient(default_app) as tc:
        for allowed_origin in (
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "https://twiggy-genie-frontend-kappa.vercel.app",
        ):
            opt = tc.options(
                "/api/auth/login",
                headers={
                    "Origin": allowed_origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert opt.status_code == 200
            assert opt.headers.get("access-control-allow-origin") == allowed_origin
            assert opt.headers.get("access-control-allow-origin") != "*"
            assert opt.headers.get("access-control-allow-credentials") == "true"

        evil_opt = tc.options(
            "/api/auth/login",
            headers={
                "Origin": "https://evil.attacker.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert evil_opt.status_code == 400

    wildcard_rejected = Settings(
        jwt_secret_key="prod-preflight-jwt-secret-key-with-more-than-32-chars",
        cors_origins="https://*,http://localhost:5173",
        mcp_allowed_hosts="*,twiggy-genie-backend-m955.onrender.com",
        mcp_allowed_origins="https://*,http://127.0.0.1:5173",
        render_external_hostname="custom-render.onrender.com",
        frontend_origin="https://twiggy-genie.vercel.app/",
    )
    assert wildcard_rejected.cors_origins_list == ["http://localhost:5173", "https://twiggy-genie.vercel.app"]
    assert wildcard_rejected.mcp_allowed_hosts_list == [
        "twiggy-genie-backend-m955.onrender.com",
        "custom-render.onrender.com",
        "custom-render.onrender.com:*",
    ]
    assert wildcard_rejected.mcp_allowed_origins_list == [
        "http://127.0.0.1:5173",
        "https://twiggy-genie.vercel.app",
    ]

    prod_settings = Settings(
        app_env="production",
        jwt_secret_key="prod-preflight-jwt-secret-key-with-more-than-32-chars",
        cors_origins="https://twiggy-genie.vercel.app/, http://localhost:6274",
        mcp_server_url="https://twiggy-genie-backend.onrender.com/mcp",
        mcp_issuer_url="https://twiggy-genie-backend.onrender.com",
        mcp_resource_server_url="https://twiggy-genie-backend.onrender.com/mcp",
        mcp_allowed_hosts="twiggy-genie-backend.onrender.com,127.0.0.1:*,localhost:*",
        mcp_allowed_origins="https://twiggy-genie.vercel.app/,http://localhost:6274",
    )
    assert prod_settings.cors_origins_list == [
        "https://twiggy-genie.vercel.app",
        "http://localhost:6274",
    ]
    assert prod_settings.mcp_allowed_origins_list == [
        "https://twiggy-genie.vercel.app",
        "http://localhost:6274",
    ]

    # Forwarded HTTPS behind Render TLS terminator resolves HTTPS API base + explicit MCP URL
    fake_request = SimpleNamespace(
        url=SimpleNamespace(scheme="http", netloc="twiggy-genie-backend.onrender.com", hostname="twiggy-genie-backend.onrender.com"),
        headers={"x-forwarded-proto": "https"},
        app=None,
    )
    api_base, mcp_url, transport = _resolve_internal_targets(fake_request, prod_settings)
    assert api_base == "https://twiggy-genie-backend.onrender.com"
    assert mcp_url == "https://twiggy-genie-backend.onrender.com/mcp"
    assert transport is None

    # Fallback when MCP_SERVER_URL is default but forwarded HTTPS is present
    fallback_settings = Settings(
        jwt_secret_key="prod-preflight-jwt-secret-key-with-more-than-32-chars",
    )
    api_base2, mcp_url2, _ = _resolve_internal_targets(fake_request, fallback_settings)
    assert api_base2 == "https://twiggy-genie-backend.onrender.com"
    assert mcp_url2 == "https://twiggy-genie-backend.onrender.com/mcp"

    # Real Uvicorn CORS preflight check accepting Vercel production domain
    with run_test_uvicorn(seeded_mock_db, prod_settings) as base_url:
        with local_client(base_url) as client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            preflight = client.options(
                "/api/genie/chat",
                headers={
                    "Origin": "https://twiggy-genie.vercel.app",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert preflight.status_code == 200
            assert (
                preflight.headers.get("access-control-allow-origin")
                == "https://twiggy-genie.vercel.app"
            )

            cors_get = client.get(
                "/health",
                headers={"Origin": "https://twiggy-genie.vercel.app"},
            )
            assert cors_get.status_code == 200
            assert (
                cors_get.headers.get("access-control-allow-origin")
                == "https://twiggy-genie.vercel.app"
            )
            exposed = cors_get.headers.get("access-control-expose-headers", "").lower()
            assert "x-conversation-id" in exposed
            assert "mcp-session-id" in exposed
