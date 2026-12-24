"""MongoDB database connection, indexing, and idempotent seeding."""

from .collections import REQUIRED_COLLECTIONS, CollectionName
from .connection import MongoDatabaseManager
from .indexes import COLLECTION_INDEX_SPECS, ensure_indexes
from .seeder import (
    KNOWN_INJECTION_RESTAURANT_IDS,
    load_and_validate_dataset,
    seed_database,
    verify_seeded_database,
)

__all__ = [
    "COLLECTION_INDEX_SPECS",
    "CollectionName",
    "KNOWN_INJECTION_RESTAURANT_IDS",
    "MongoDatabaseManager",
    "REQUIRED_COLLECTIONS",
    "ensure_indexes",
    "load_and_validate_dataset",
    "seed_database",
    "verify_seeded_database",
]
