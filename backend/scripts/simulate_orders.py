"""Reproducible CLI worker for advancing order lifecycle states."""

import argparse
import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database import MongoDatabaseManager
from app.repositories import OrderRepository
from app.services import OrderSimulatorService


def main() -> int:
    """Advance orders deterministically by ID or poll due orders in batch/watch mode."""
    parser = argparse.ArgumentParser(
        description="Advance Twiggy Genie orders through the delivery lifecycle."
    )
    parser.add_argument("--order-id", help="Advance a specific order ID.")
    parser.add_argument(
        "--steps",
        type=int,
        default=1,
        help="Number of deterministic transitions to apply to --order-id.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Advance all active orders whose elapsed interval meets --step-seconds.",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Continuously poll and advance due orders until interrupted.",
    )
    parser.add_argument(
        "--step-seconds",
        type=int,
        default=None,
        help="Override ORDER_LIFECYCLE_STEP_SECONDS interval.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if not settings.has_mongodb_uri():
        print(json.dumps({"status": "blocked", "reason": "MONGODB_URI is not configured."}), file=sys.stderr)
        return 2

    manager = MongoDatabaseManager(settings=settings)
    try:
        manager.ping()
        db = manager.get_database()
        simulator = OrderSimulatorService(
            order_repo=OrderRepository(db),
            settings=settings,
        )

        if args.order_id:
            transitions = []
            for _ in range(max(1, args.steps)):
                updated = simulator.advance_order(args.order_id)
                transitions.append(
                    {"order_id": updated.id, "status": updated.status.value, "updated_at": str(updated.updated_at)}
                )
            print(json.dumps({"mode": "single-order", "transitions": transitions}, indent=2))
            return 0

        if args.once:
            advanced = simulator.advance_due_orders(step_seconds=args.step_seconds)
            print(
                json.dumps(
                    {
                        "mode": "batch-once",
                        "advanced_count": len(advanced),
                        "orders": [{"order_id": o.id, "status": o.status.value} for o in advanced],
                    },
                    indent=2,
                )
            )
            return 0

        if args.watch:
            interval = args.step_seconds or settings.order_lifecycle_step_seconds
            print(f"Watching active orders every {interval}s (Ctrl+C to stop)...", flush=True)
            while True:
                advanced = simulator.advance_due_orders(step_seconds=interval)
                if advanced:
                    print(
                        json.dumps(
                            {
                                "advanced_count": len(advanced),
                                "orders": [{"order_id": o.id, "status": o.status.value} for o in advanced],
                            }
                        ),
                        flush=True,
                    )
                time.sleep(max(1, min(interval, 5)))

        parser.print_help()
        return 1
    finally:
        manager.close()


if __name__ == "__main__":
    raise SystemExit(main())
