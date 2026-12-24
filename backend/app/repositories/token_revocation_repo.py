"""Repository for the `token_revocations` collection."""

from typing import Optional

from pymongo.client_session import ClientSession

from ..database.collections import CollectionName
from ..models import TokenRevocationDocument
from .base import BaseRepository


class TokenRevocationRepository(BaseRepository[TokenRevocationDocument]):
    """Data access layer for revoked bearer tokens."""

    collection_name = CollectionName.TOKEN_REVOCATIONS.value
    model_cls = TokenRevocationDocument

    def revoke(
        self,
        revocation: TokenRevocationDocument,
        *,
        session: Optional[ClientSession] = None,
    ) -> TokenRevocationDocument:
        """Idempotently record a revoked token `jti`."""
        self.collection.update_one(
            {"jti": revocation.jti},
            {"$setOnInsert": revocation.model_dump()},
            upsert=True,
            session=session,
        )
        return revocation

    def is_revoked(
        self,
        jti: str,
        *,
        session: Optional[ClientSession] = None,
    ) -> bool:
        """Return True if the token `jti` has been revoked."""
        return self.collection.find_one({"jti": jti}, {"_id": 1}, session=session) is not None
