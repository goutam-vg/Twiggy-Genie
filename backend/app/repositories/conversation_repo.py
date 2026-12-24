"""Repository for the `conversations` collection."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pymongo import DESCENDING, ReturnDocument
from pymongo.client_session import ClientSession

from ..database.collections import CollectionName
from ..models import ConversationDocument, ConversationMessage
from .base import BaseRepository


class ConversationRepository(BaseRepository[ConversationDocument]):
    """Data access layer for multi-turn Genie conversation state."""

    collection_name = CollectionName.CONVERSATIONS.value
    model_cls = ConversationDocument

    def create(
        self,
        conversation: ConversationDocument,
        *,
        session: Optional[ClientSession] = None,
    ) -> ConversationDocument:
        """Persist a new conversation document."""
        self.collection.insert_one(conversation.model_dump(), session=session)
        return conversation

    def get_by_id_raw(
        self,
        conversation_id: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[ConversationDocument]:
        """Lookup conversation regardless of owner (used strictly to distinguish 403 vs 404)."""
        return self.find_one({"id": conversation_id}, session=session)

    def get_by_id_for_user(
        self,
        conversation_id: str,
        user_id: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[ConversationDocument]:
        """Return a conversation only if owned by `user_id`."""
        return self.find_one({"id": conversation_id, "user_id": user_id}, session=session)

    def delete_for_user(
        self,
        conversation_id: str,
        user_id: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> bool:
        """Delete a conversation only if owned by `user_id`."""
        result = self.collection.delete_one(
            {"id": conversation_id, "user_id": user_id},
            session=session,
        )
        return result.deleted_count > 0

    def list_for_user(
        self,
        user_id: str,
        *,
        limit: int = 20,
        session: Optional[ClientSession] = None,
    ) -> List[ConversationDocument]:
        """List recent conversations for `user_id`."""
        return self.find_many(
            {"user_id": user_id},
            sort=[("updated_at", DESCENDING)],
            limit=limit,
            session=session,
        )

    def append_messages(
        self,
        conversation_id: str,
        user_id: str,
        messages: List[ConversationMessage],
        *,
        updated_fields: Optional[Dict[str, Any]] = None,
        session: Optional[ClientSession] = None,
    ) -> Optional[ConversationDocument]:
        """Append one or more message turns to a user-owned conversation."""
        now = datetime.now(timezone.utc)
        set_fields: Dict[str, Any] = {"updated_at": now}
        if updated_fields:
            set_fields.update(updated_fields)
        update_doc: Dict[str, Any] = {"$set": set_fields}
        if messages:
            update_doc["$push"] = {
                "messages": {"$each": [m.model_dump() for m in messages]}
            }

        doc = self.collection.find_one_and_update(
            {"id": conversation_id, "user_id": user_id},
            update_doc,
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)
