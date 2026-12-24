"""Deterministic, atomic order lifecycle simulator service."""

from datetime import datetime, timezone
from typing import Dict, List, Optional

from pymongo import ReturnDocument

from ..core.config import Settings
from ..core.exceptions import ConflictError, NotFoundError
from ..models import OrderDocument, OrderStatus, OrderStatusEvent
from ..repositories import OrderRepository

NEXT_LIFECYCLE_STATUS: Dict[OrderStatus, OrderStatus] = {
    OrderStatus.PLACED: OrderStatus.ACCEPTED,
    OrderStatus.ACCEPTED: OrderStatus.PREPARING,
    OrderStatus.PREPARING: OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.OUT_FOR_DELIVERY: OrderStatus.DELIVERED,
}

ACTIVE_SIMULATION_STATUSES = [s.value for s in NEXT_LIFECYCLE_STATUS]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class OrderSimulatorService:
    """Advances orders atomically through PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""

    def __init__(self, *, order_repo: OrderRepository, settings: Settings) -> None:
        self._order_repo = order_repo
        self._settings = settings

    def advance_order(
        self,
        order_id: str,
        *,
        expected_from_status: Optional[OrderStatus] = None,
        note: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> OrderDocument:
        """Atomically advance a single order one step forward in its lifecycle."""
        current = self._order_repo.find_one({"id": order_id})
        if current is None:
            raise NotFoundError(f"Order '{order_id}' not found.")

        if expected_from_status is not None and current.status != expected_from_status:
            raise ConflictError(
                f"Order '{order_id}' is in status '{current.status.value}', expected '{expected_from_status.value}'."
            )

        next_status = NEXT_LIFECYCLE_STATUS.get(current.status)
        if next_status is None:
            raise ConflictError(
                f"Order '{order_id}' is in terminal status '{current.status.value}' and cannot advance."
            )

        ts = now or datetime.now(timezone.utc)
        event = OrderStatusEvent(
            status=next_status,
            timestamp=ts,
            note=note or f"Simulated transition from {current.status.value} to {next_status.value}.",
        )
        updated_doc = self._order_repo.collection.find_one_and_update(
            {"id": order_id, "status": current.status.value},
            {
                "$set": {"status": next_status.value, "updated_at": ts},
                "$push": {"status_history": event.model_dump()},
            },
            return_document=ReturnDocument.AFTER,
        )
        if updated_doc is None:
            raise ConflictError(
                f"Duplicate or concurrent transition prevented for order '{order_id}'."
            )
        return self._order_repo._to_model(updated_doc)

    def advance_due_orders(
        self,
        *,
        step_seconds: Optional[int] = None,
        now: Optional[datetime] = None,
    ) -> List[OrderDocument]:
        """Advance all active orders whose last update elapsed >= `step_seconds`."""
        interval = (
            self._settings.order_lifecycle_step_seconds
            if step_seconds is None
            else step_seconds
        )
        ts = now or datetime.now(timezone.utc)
        active_orders = self._order_repo.find_many(
            {"status": {"$in": ACTIVE_SIMULATION_STATUSES}},
            limit=0,
        )
        advanced: List[OrderDocument] = []
        for order in active_orders:
            elapsed = (ts - _ensure_utc(order.updated_at)).total_seconds()
            if elapsed >= interval:
                try:
                    updated = self.advance_order(
                        order.id,
                        expected_from_status=order.status,
                        now=ts,
                    )
                    advanced.append(updated)
                except ConflictError:
                    # Concurrent worker already transitioned this order cleanly.
                    continue
        return advanced
