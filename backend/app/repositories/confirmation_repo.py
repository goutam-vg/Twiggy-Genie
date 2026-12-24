"""Repository for the `order_confirmations` collection with atomic consumption."""

from datetime import datetime, timezone
from typing import Optional

from pymongo import ReturnDocument
from pymongo.client_session import ClientSession

from ..database.collections import CollectionName
from ..models import OrderConfirmationDocument
from .base import BaseRepository


class OrderConfirmationRepository(BaseRepository[OrderConfirmationDocument]):
    """Data access layer for hashed, single-use order confirmation tokens."""

    collection_name = CollectionName.ORDER_CONFIRMATIONS.value
    model_cls = OrderConfirmationDocument

    def create(
        self,
        confirmation: OrderConfirmationDocument,
        *,
        session: Optional[ClientSession] = None,
    ) -> OrderConfirmationDocument:
        """Persist a newly generated confirmation record."""
        self.collection.insert_one(confirmation.model_dump(), session=session)
        return confirmation

    def get_by_hash(
        self,
        confirmation_hash: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[OrderConfirmationDocument]:
        """Lookup a confirmation record by SHA-256 confirmation hash."""
        return self.find_one({"confirmation_hash": confirmation_hash}, session=session)

    def approve_high_value(
        self,
        confirmation_hash: str,
        user_id: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[OrderConfirmationDocument]:
        """Mark an unconsumed >₹2,000 confirmation as explicitly user-approved."""
        now = datetime.now(timezone.utc)
        doc = self.collection.find_one_and_update(
            {
                "confirmation_hash": confirmation_hash,
                "user_id": user_id,
                "consumed": False,
                "expires_at": {"$gt": now},
            },
            {
                "$set": {
                    "high_value_approved": True,
                    "high_value_approved_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)

    def consume_atomically(
        self,
        confirmation_hash: str,
        user_id: str,
        cart_version: int,
        order_id: str,
        *,
        now: Optional[datetime] = None,
        session: Optional[ClientSession] = None,
    ) -> Optional[OrderConfirmationDocument]:
        """Atomically consume a valid, unconsumed, unexpired, user-owned confirmation."""
        ts = now or datetime.now(timezone.utc)
        doc = self.collection.find_one_and_update(
            {
                "confirmation_hash": confirmation_hash,
                "user_id": user_id,
                "cart_version": cart_version,
                "consumed": False,
                "expires_at": {"$gt": ts},
                "$or": [
                    {"requires_high_value_approval": False},
                    {"high_value_approved": True},
                ],
            },
            {
                "$set": {
                    "consumed": True,
                    "consumed_at": ts,
                    "order_id": order_id,
                }
            },
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)
