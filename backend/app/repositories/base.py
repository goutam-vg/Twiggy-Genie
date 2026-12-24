"""Shared base repository for PyMongo collections."""

from typing import Any, Dict, Generic, List, Optional, Sequence, Tuple, Type, TypeVar

from pydantic import BaseModel
from pymongo.client_session import ClientSession
from pymongo.collection import Collection
from pymongo.database import Database

ModelT = TypeVar("ModelT", bound=BaseModel)


class BaseRepository(Generic[ModelT]):
    """Generic repository encapsulating common PyMongo query and mapping behavior."""

    collection_name: str
    model_cls: Type[ModelT]

    def __init__(self, db: Database) -> None:
        self._db = db

    @property
    def collection(self) -> Collection:
        """Return the underlying PyMongo collection."""
        return self._db[self.collection_name]

    def _to_model(self, doc: Optional[Dict[str, Any]]) -> Optional[ModelT]:
        if doc is None:
            return None
        clean = {k: v for k, v in doc.items() if k != "_id"}
        return self.model_cls.model_validate(clean)

    def _to_models(self, docs: Sequence[Dict[str, Any]]) -> List[ModelT]:
        results: List[ModelT] = []
        for doc in docs:
            clean = {k: v for k, v in doc.items() if k != "_id"}
            results.append(self.model_cls.model_validate(clean))
        return results

    def find_one(
        self,
        query: Dict[str, Any],
        *,
        session: Optional[ClientSession] = None,
    ) -> Optional[ModelT]:
        """Find a single document matching `query`."""
        doc = self.collection.find_one(query, session=session)
        return self._to_model(doc)

    def find_many(
        self,
        query: Optional[Dict[str, Any]] = None,
        *,
        sort: Optional[List[Tuple[str, int]]] = None,
        limit: int = 0,
        skip: int = 0,
        session: Optional[ClientSession] = None,
    ) -> List[ModelT]:
        """Find documents matching `query` with optional sorting and pagination."""
        cursor = self.collection.find(query or {}, session=session)
        if sort:
            cursor = cursor.sort(sort)
        if skip > 0:
            cursor = cursor.skip(skip)
        if limit > 0:
            cursor = cursor.limit(limit)
        return self._to_models(list(cursor))

    def count(
        self,
        query: Optional[Dict[str, Any]] = None,
        *,
        session: Optional[ClientSession] = None,
    ) -> int:
        """Count documents matching `query`."""
        return self.collection.count_documents(query or {}, session=session)
