"""Repository for the `orders` collection."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pymongo import DESCENDING, ReturnDocument
from pymongo.client_session import ClientSession

from ..database.collections import CollectionName
from ..models import OrderDocument, OrderStatus, OrderStatusEvent
from .base import BaseRepository


class OrderRepository(BaseRepository[OrderDocument]):
    """Data access layer for user-owned orders and lifecycle transitions."""

    collection_name = CollectionName.ORDERS.value
    model_cls = OrderDocument

    def create(
        self,
        order: OrderDocument,
        *,
        session: Optional[ClientSession] = None,
    ) -> OrderDocument:
        """Persist a new placed order."""
        self.collection.insert_one(order.model_dump(), session=session)
        return order

    def get_by_id_for_user(
        self,
        order_id: str,
        user_id: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[OrderDocument]:
        """Fetch an order only if it belongs to `user_id`."""
        return self.find_one({"id": order_id, "user_id": user_id}, session=session)

    def list_for_user(
        self,
        user_id: str,
        *,
        status: Optional[OrderStatus] = None,
        limit: int = 20,
        session: Optional[ClientSession] = None,
    ) -> List[OrderDocument]:
        """List orders belonging to `user_id`, newest first."""
        query: Dict[str, Any] = {"user_id": user_id}
        if status is not None:
            query["status"] = status.value
        return self.find_many(
            query,
            sort=[("created_at", DESCENDING)],
            limit=limit,
            session=session,
        )

    def transition_status(
        self,
        order_id: str,
        user_id: str,
        *,
        allowed_from: List[OrderStatus],
        new_status: OrderStatus,
        event: OrderStatusEvent,
        extra_fields: Optional[Dict[str, Any]] = None,
        session: Optional[ClientSession] = None,
    ) -> Optional[OrderDocument]:
        """Atomically transition an order's lifecycle state when permitted."""
        now = datetime.now(timezone.utc)
        set_fields: Dict[str, Any] = {
            "status": new_status.value,
            "updated_at": now,
        }
        if extra_fields:
            set_fields.update(extra_fields)

        doc = self.collection.find_one_and_update(
            {
                "id": order_id,
                "user_id": user_id,
                "status": {"$in": [s.value for s in allowed_from]},
            },
            {
                "$set": set_fields,
                "$push": {"status_history": event.model_dump()},
            },
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)
