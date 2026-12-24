"""Repository for the `carts` collection with optimistic version locking."""

from datetime import datetime, timezone
from typing import Optional

from pymongo import ReturnDocument
from pymongo.client_session import ClientSession

from ..database.collections import CollectionName
from ..models import CartDocument
from .base import BaseRepository


class CartRepository(BaseRepository[CartDocument]):
    """Data access layer for per-user single-restaurant shopping carts."""

    collection_name = CollectionName.CARTS.value
    model_cls = CartDocument

    def get_by_user_id(
        self,
        user_id: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[CartDocument]:
        """Return the active cart belonging to `user_id`."""
        return self.find_one({"user_id": user_id}, session=session)

    def create(
        self,
        cart: CartDocument,
        *,
        session: Optional[ClientSession] = None,
    ) -> CartDocument:
        """Insert a new user cart document."""
        self.collection.insert_one(cart.model_dump(), session=session)
        return cart

    def update_if_version_matches(
        self,
        user_id: str,
        expected_version: int,
        updated_cart: CartDocument,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[CartDocument]:
        """Atomically update a cart only if its version matches `expected_version`."""
        payload = updated_cart.model_dump()
        payload["version"] = expected_version + 1
        payload["updated_at"] = datetime.now(timezone.utc)
        doc = self.collection.find_one_and_update(
            {"user_id": user_id, "version": expected_version},
            {"$set": payload},
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)

    def clear_if_version_matches(
        self,
        user_id: str,
        expected_version: int,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[CartDocument]:
        """Clear cart items and restaurant binding while bumping cart version."""
        now = datetime.now(timezone.utc)
        doc = self.collection.find_one_and_update(
            {"user_id": user_id, "version": expected_version},
            {
                "$set": {
                    "restaurant_id": None,
                    "restaurant_name": None,
                    "items": [],
                    "subtotal": 0,
                    "item_count": 0,
                    "estimated_prep_minutes": 0,
                    "version": expected_version + 1,
                    "updated_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)
