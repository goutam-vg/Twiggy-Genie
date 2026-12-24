"""Repository for the `users` collection."""

from datetime import datetime, timezone
from typing import Optional

from pymongo import ReturnDocument
from pymongo.client_session import ClientSession

from ..database.collections import CollectionName
from ..models import UserDocument, UserProfile
from .base import BaseRepository


class UserRepository(BaseRepository[UserDocument]):
    """Data access layer for registered and evaluation users."""

    collection_name = CollectionName.USERS.value
    model_cls = UserDocument

    def create(
        self,
        user: UserDocument,
        *,
        session: Optional[ClientSession] = None,
    ) -> UserDocument:
        """Insert a new user document."""
        payload = user.model_dump()
        self.collection.insert_one(payload, session=session)
        return user

    def get_by_id(
        self,
        user_id: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[UserDocument]:
        """Return user by unique application `id`."""
        return self.find_one({"id": user_id}, session=session)

    def get_by_email(
        self,
        email: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[UserDocument]:
        """Return user by case-normalized email address."""
        return self.find_one({"email": email.strip().lower()}, session=session)

    def update_profile(
        self,
        user_id: str,
        profile: UserProfile,
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[UserDocument]:
        """Replace a user's embedded dietary and delivery profile."""
        now = datetime.now(timezone.utc)
        doc = self.collection.find_one_and_update(
            {"id": user_id},
            {"$set": {"profile": profile.model_dump(), "updated_at": now}},
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)

    def set_password_reset(
        self,
        user_id: str,
        *,
        reset_hash: str,
        expires_at: datetime,
        session: Optional[ClientSession] = None,
    ) -> Optional[UserDocument]:
        """Store a SHA-256 hashed single-use password reset token with expiry."""
        now = datetime.now(timezone.utc)
        doc = self.collection.find_one_and_update(
            {"id": user_id, "is_active": True},
            {
                "$set": {
                    "password_reset_hash": reset_hash,
                    "password_reset_expires_at": expires_at,
                    "updated_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)

    def consume_password_reset(
        self,
        *,
        reset_hash: str,
        new_password_hash: str,
        now: Optional[datetime] = None,
        session: Optional[ClientSession] = None,
    ) -> Optional[UserDocument]:
        """Atomically verify an unexpired reset hash, rotate password, and invalidate token."""
        ts = now or datetime.now(timezone.utc)
        doc = self.collection.find_one_and_update(
            {
                "password_reset_hash": reset_hash,
                "password_reset_expires_at": {"$gt": ts},
                "is_active": True,
            },
            {
                "$set": {
                    "password_hash": new_password_hash,
                    "updated_at": ts,
                },
                "$unset": {
                    "password_reset_hash": "",
                    "password_reset_expires_at": "",
                },
            },
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        return self._to_model(doc)
