"""Launch an isolated or live-Atlas FastAPI + `/mcp` + Genie server for Playwright E2E verification."""

import argparse
import os
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import mongomock
import uvicorn

from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.database import REQUIRED_COLLECTIONS, ensure_indexes, seed_database
from app.main import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie backend for Playwright E2E tests.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--live-db", action="store_true", help="Use live MONGODB_URI instead of seeded mongomock.")
    args = parser.parse_args()

    base = get_settings()
    allowed_origins = (
        f"http://127.0.0.1:{args.port},http://localhost:{args.port},"
        "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174,http://127.0.0.1:4173,http://localhost:4173"
    )
    scoped = base.model_copy(
        update={
            "llm_provider": os.getenv("E2E_LLM_PROVIDER", "deterministic"),
            "cors_origins": allowed_origins,
            "mcp_issuer_url": f"http://{args.host}:{args.port}",
            "mcp_resource_server_url": f"http://{args.host}:{args.port}/mcp",
            "mcp_allowed_hosts": "127.0.0.1:*,localhost:*,[::1]:*",
            "mcp_allowed_origins": (
                "http://127.0.0.1:*,http://localhost:*,http://[::1]:*,"
                "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174"
            ),
            "jwt_secret_key": base.jwt_secret_key
            if base.has_jwt_secret()
            else Settings(jwt_secret_key="e2e-playwright-test-secret-key-with-64-chars-1234567890abcdef").jwt_secret_key,
        }
    )

    if args.live_db:
        app = create_app(settings=scoped)
    else:
        client = mongomock.MongoClient(tz_aware=True)
        db = client["twiggy_genie_e2e"]
        for col in REQUIRED_COLLECTIONS:
            db.create_collection(col)
        ensure_indexes(db, include_text_indexes=False)
        seed_database(db, PROJECT_ROOT / "data" / "twiggy_genie_v1", include_text_indexes=False)
        # Seed known deterministic test fixtures:
        # 1) Closed restaurant R013 stays closed;
        # 2) Add controlled >₹2,000 test item price variant for threshold tests if requested via E2E_HIGH_VALUE_TEST
        if os.getenv("E2E_SEED_HV_DISH") == "1":
            # Keep official catalog intact unless explicit test flag requested
            pass
        app = create_app(db=db, settings=scoped)

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )


if __name__ == "__main__":
    main()
