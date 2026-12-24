"""CLI entrypoint for idempotent MongoDB Atlas seeding and verification."""

import argparse
import json
import sys
from pathlib import Path

# Allow direct execution via `python backend/scripts/seed_database.py`
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database import (
    MongoDatabaseManager,
    load_and_validate_dataset,
    seed_database,
    verify_seeded_database,
)


def main() -> int:
    """Validate dataset and run idempotent seeding/verification against MongoDB."""
    parser = argparse.ArgumentParser(
        description="Idempotently seed and verify Twiggy Genie MongoDB collections."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate dataset files locally without connecting to MongoDB.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify existing MongoDB collections, indexes, and dataset parity without writing.",
    )
    parser.add_argument(
        "--repeat-check",
        action="store_true",
        help="Run seed_database twice to demonstrate and verify idempotency.",
    )
    args = parser.parse_args()

    settings = get_settings()
    dataset = load_and_validate_dataset(settings.dataset_dir)

    if args.dry_run:
        summary = {
            "mode": "dry-run",
            "dataset_dir": str(settings.dataset_dir),
            "restaurants_validated": len(dataset.restaurants),
            "dishes_validated": len(dataset.dishes),
            "intents_validated": len(dataset.intents),
            "mongodb_uri_configured": settings.has_mongodb_uri(),
        }
        print(json.dumps(summary, indent=2))
        return 0

    if not settings.has_mongodb_uri():
        print(
            json.dumps(
                {
                    "status": "blocked",
                    "reason": "MONGODB_URI is not set in environment variables or .env.",
                    "database": settings.mongodb_db_name,
                    "dataset_validated_locally": True,
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    manager = MongoDatabaseManager(settings=settings)
    try:
        ping_info = manager.ping()
        db = manager.get_database()

        seed_runs = []
        if not args.verify_only:
            seed_runs.append(seed_database(db, settings.dataset_dir))
            if args.repeat_check:
                seed_runs.append(seed_database(db, settings.dataset_dir))

        verification = verify_seeded_database(db, settings.dataset_dir)
        output = {
            "status": "passed" if verification["checks"]["all_passed"] else "failed",
            "connection": ping_info,
            "supports_transactions": manager.supports_transactions(),
            "seed_runs": seed_runs,
            "verification": verification,
        }
        print(json.dumps(output, indent=2, default=str))
        return 0 if verification["checks"]["all_passed"] else 1
    finally:
        manager.close()


if __name__ == "__main__":
    raise SystemExit(main())
