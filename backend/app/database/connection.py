"""MongoDB Atlas connection manager using PyMongo."""

from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

from pymongo import MongoClient
from pymongo.client_session import ClientSession
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import CollectionInvalid, PyMongoError

from ..core.config import Settings, get_settings
from .collections import REQUIRED_COLLECTIONS


class MongoDatabaseManager:
    """Manages PyMongo MongoClient lifecycle, database access, and sessions."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[MongoClient] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client = client

    @property
    def db_name(self) -> str:
        """Return configured MongoDB database name."""
        return self._settings.mongodb_db_name

    def get_client(self) -> MongoClient:
        """Return an initialized, timezone-aware PyMongo client."""
        if self._client is None:
            uri = self._settings.get_mongodb_uri()
            self._client = MongoClient(
                uri,
                serverSelectionTimeoutMS=self._settings.mongodb_server_selection_timeout_ms,
                tz_aware=True,
                retryWrites=True,
            )
        return self._client

    def get_database(self) -> Database:
        """Return the configured MongoDB database instance."""
        return self.get_client()[self._settings.mongodb_db_name]

    def get_collection(self, name: str) -> Collection:
        """Return a named collection from the configured database."""
        return self.get_database()[name]

    def ping(self) -> Dict[str, Any]:
        """Verify live MongoDB connectivity via the `ping` admin command."""
        client = self.get_client()
        result = client.admin.command("ping")
        return {
            "ok": bool(result.get("ok")),
            "database": self._settings.mongodb_db_name,
            "uri_masked": self._settings.masked_mongodb_uri(),
        }

    def ensure_collections(self) -> Dict[str, Any]:
        """Ensure all eight required MongoDB collections exist."""
        db = self.get_database()
        existing = set(db.list_collection_names())
        created = []
        for coll_name in REQUIRED_COLLECTIONS:
            if coll_name not in existing:
                try:
                    db.create_collection(coll_name)
                    created.append(coll_name)
                except CollectionInvalid:
                    pass
        return {
            "required": list(REQUIRED_COLLECTIONS),
            "created": created,
            "present": sorted(set(db.list_collection_names()) & set(REQUIRED_COLLECTIONS)),
        }

    def supports_transactions(self) -> bool:
        """Return True when connected to a replica set or mongos supporting transactions."""
        try:
            hello = self.get_client().admin.command("hello")
            return bool(hello.get("setName") or hello.get("msg") == "isdbgrid")
        except PyMongoError:
            return False

    @contextmanager
    def session(self) -> Iterator[ClientSession]:
        """Yield a PyMongo client session for atomic operations."""
        client = self.get_client()
        with client.start_session() as sess:
            yield sess

    def close(self) -> None:
        """Close the underlying MongoClient if initialized."""
        if self._client is not None:
            self._client.close()
            self._client = None
