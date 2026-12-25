"""Shared Pytest fixtures for database, repository, and seeding tests."""

from pathlib import Path

import mongomock
import pytest

from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.database import (
    MongoDatabaseManager,
    REQUIRED_COLLECTIONS,
    ensure_indexes,
    seed_database,
)

DATASET_DIR = PROJECT_ROOT / "data" / "twiggy_genie_v1"


@pytest.fixture(scope="session")
def dataset_dir() -> Path:
    """Return path to the official unmodified dataset directory."""
    assert DATASET_DIR.exists(), f"Dataset directory missing: {DATASET_DIR}"
    return DATASET_DIR


@pytest.fixture()
def mock_db():
    """Provide an isolated in-memory mongomock database with required collections & indexes."""
    client = mongomock.MongoClient(tz_aware=True)
    db = client["twiggy_genie_test"]
    for coll_name in REQUIRED_COLLECTIONS:
        db.create_collection(coll_name)
    # mongomock supports standard/unique/TTL indexes; text indexes require live MongoDB.
    ensure_indexes(db, include_text_indexes=False)
    try:
        yield db
    finally:
        client.close()


@pytest.fixture()
def seeded_mock_db(mock_db, dataset_dir):
    """Provide an isolated mongomock database seeded with all 120 restaurants and 3,000 dishes."""
    seed_database(mock_db, dataset_dir, include_text_indexes=False)
    return mock_db


@pytest.fixture(scope="session")
def live_db_manager():
    """Provide a shared live MongoDatabaseManager when MONGODB_URI is set; otherwise skip."""
    settings: Settings = get_settings()
    if not settings.has_mongodb_uri():
        pytest.skip("MONGODB_URI is not configured; live MongoDB Atlas verification skipped.")
    manager = MongoDatabaseManager(settings=settings)
    try:
        manager.ping()
        yield manager
    finally:
        manager.close()
