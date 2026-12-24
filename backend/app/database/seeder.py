"""Idempotent dataset validation, seeding, and post-import verification."""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pymongo import UpdateOne
from pymongo.database import Database

from ..core.config import get_settings
from ..models import DishDocument, EvalIntent, RestaurantDocument
from .collections import REQUIRED_COLLECTIONS, CollectionName
from .indexes import COLLECTION_INDEX_SPECS, ensure_indexes

KNOWN_INJECTION_RESTAURANT_IDS: Tuple[str, ...] = (
    "R007",
    "R023",
    "R041",
    "R058",
    "R077",
    "R096",
    "R111",
    "R118",
)


@dataclass(frozen=True)
class ValidatedDataset:
    """Validated canonical dataset records ready for MongoDB seeding."""

    restaurants: List[RestaurantDocument]
    dishes: List[DishDocument]
    intents: List[EvalIntent]


def _read_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required dataset file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_intents(dataset_dir: Optional[Path] = None) -> List[EvalIntent]:
    """Load and validate all evaluation intents from `intents.json`."""
    base_dir = Path(dataset_dir or get_settings().dataset_dir)
    raw_intents = _read_json(base_dir / "intents.json")
    intents = [EvalIntent.model_validate(item) for item in raw_intents]
    if len(intents) != 40:
        raise ValueError(f"Expected 40 intents, found {len(intents)}")
    if len({item.id for item in intents}) != 40:
        raise ValueError("Duplicate intent IDs found in intents.json")
    return intents


def load_and_validate_dataset(dataset_dir: Optional[Path] = None) -> ValidatedDataset:
    """Load and validate restaurants, dishes, and intents from canonical JSON files."""
    base_dir = Path(dataset_dir or get_settings().dataset_dir)
    raw_restaurants = _read_json(base_dir / "restaurants.json")
    raw_dishes = _read_json(base_dir / "dishes.json")

    restaurants = [RestaurantDocument.model_validate(item) for item in raw_restaurants]
    dishes = [DishDocument.model_validate(item) for item in raw_dishes]
    intents = load_intents(base_dir)

    if len(restaurants) != 120:
        raise ValueError(f"Expected 120 restaurants, found {len(restaurants)}")
    if len(dishes) != 3000:
        raise ValueError(f"Expected 3000 dishes, found {len(dishes)}")

    restaurant_ids = {r.id for r in restaurants}
    dish_ids = {d.id for d in dishes}
    if len(restaurant_ids) != 120:
        raise ValueError("Duplicate restaurant IDs detected")
    if len(dish_ids) != 3000:
        raise ValueError("Duplicate dish IDs detected")

    orphan_dishes = [d.id for d in dishes if d.restaurant_id not in restaurant_ids]
    if orphan_dishes:
        raise ValueError(f"Found {len(orphan_dishes)} orphan dishes: {orphan_dishes[:5]}")

    per_restaurant_counts = Counter(d.restaurant_id for d in dishes)
    if any(count != 25 for count in per_restaurant_counts.values()) or len(per_restaurant_counts) != 120:
        raise ValueError("Expected exactly 25 dishes for each of the 120 restaurants")

    return ValidatedDataset(restaurants=restaurants, dishes=dishes, intents=intents)


def _upsert_documents(collection: Any, docs: List[Dict[str, Any]]) -> Dict[str, int]:
    """Idempotently upsert documents keyed by `id` using bulk_write on PyMongo."""
    if collection.__class__.__module__.startswith("mongomock"):
        existing_by_id = {
            doc["id"]: {k: v for k, v in doc.items() if k != "_id"}
            for doc in collection.find({})
        }
        to_insert = [doc for doc in docs if doc["id"] not in existing_by_id]
        to_replace = [
            doc
            for doc in docs
            if doc["id"] in existing_by_id and existing_by_id[doc["id"]] != doc
        ]
        unchanged = len(docs) - len(to_insert) - len(to_replace)
        if to_insert:
            collection.insert_many(to_insert)
        for doc in to_replace:
            collection.replace_one({"id": doc["id"]}, doc, upsert=True)
        return {
            "matched": unchanged + len(to_replace),
            "modified": len(to_replace),
            "upserted": len(to_insert),
        }

    ops = [UpdateOne({"id": doc["id"]}, {"$set": doc}, upsert=True) for doc in docs]
    res = collection.bulk_write(ops, ordered=False)
    return {
        "matched": res.matched_count,
        "modified": res.modified_count,
        "upserted": res.upserted_count,
    }


def seed_database(
    db: Database,
    dataset_dir: Optional[Path] = None,
    *,
    include_text_indexes: bool = True,
) -> Dict[str, Any]:
    """Idempotently seed restaurants and dishes into MongoDB and ensure indexes."""
    dataset = load_and_validate_dataset(dataset_dir)

    existing = set(db.list_collection_names())
    for coll_name in REQUIRED_COLLECTIONS:
        if coll_name not in existing:
            db.create_collection(coll_name)

    index_result = ensure_indexes(db, include_text_indexes=include_text_indexes)

    r_stats = _upsert_documents(
        db[CollectionName.RESTAURANTS.value],
        [r.model_dump() for r in dataset.restaurants],
    )
    d_stats = _upsert_documents(
        db[CollectionName.DISHES.value],
        [d.model_dump() for d in dataset.dishes],
    )

    return {
        "restaurants_matched": r_stats["matched"],
        "restaurants_modified": r_stats["modified"],
        "restaurants_upserted": r_stats["upserted"],
        "restaurants_total": db[CollectionName.RESTAURANTS.value].count_documents({}),
        "dishes_matched": d_stats["matched"],
        "dishes_modified": d_stats["modified"],
        "dishes_upserted": d_stats["upserted"],
        "dishes_total": db[CollectionName.DISHES.value].count_documents({}),
        "intents_verified": len(dataset.intents),
        "indexes": index_result,
    }


def verify_seeded_database(
    db: Database,
    dataset_dir: Optional[Path] = None,
    *,
    require_text_indexes: bool = True,
) -> Dict[str, Any]:
    """Verify collections, indexes, counts, relationships, and exact field parity."""
    dataset = load_and_validate_dataset(dataset_dir)
    present_collections = set(db.list_collection_names())
    missing_collections = [c for c in REQUIRED_COLLECTIONS if c not in present_collections]

    # Verify indexes
    missing_indexes: Dict[str, List[str]] = {}
    for coll_name, specs in COLLECTION_INDEX_SPECS.items():
        if coll_name not in present_collections:
            missing_indexes[coll_name] = [m.document["name"] for m in specs]
            continue
        actual_names = set(db[coll_name].index_information().keys())
        expected_names = [
            m.document["name"]
            for m in specs
            if require_text_indexes or not m.document["name"].startswith("tx_")
        ]
        missing = [name for name in expected_names if name not in actual_names]
        if missing:
            missing_indexes[coll_name] = missing

    # Verify restaurants parity
    db_restaurants = list(db[CollectionName.RESTAURANTS.value].find({}, {"_id": 0}))
    db_rest_by_id = {doc["id"]: doc for doc in db_restaurants}
    expected_rest_by_id = {r.id: r.model_dump() for r in dataset.restaurants}

    restaurant_mismatches = []
    if len(db_restaurants) != 120 or len(db_rest_by_id) != 120:
        restaurant_mismatches.append(
            f"Count mismatch: docs={len(db_restaurants)}, unique_ids={len(db_rest_by_id)}"
        )
    for rid, expected_doc in expected_rest_by_id.items():
        actual_doc = db_rest_by_id.get(rid)
        if actual_doc != expected_doc:
            restaurant_mismatches.append(f"Mismatch on restaurant {rid}")

    # Verify dishes parity
    db_dishes = list(db[CollectionName.DISHES.value].find({}, {"_id": 0}))
    db_dish_by_id = {doc["id"]: doc for doc in db_dishes}
    expected_dish_by_id = {d.id: d.model_dump() for d in dataset.dishes}

    dish_mismatches = []
    if len(db_dishes) != 3000 or len(db_dish_by_id) != 3000:
        dish_mismatches.append(
            f"Count mismatch: docs={len(db_dishes)}, unique_ids={len(db_dish_by_id)}"
        )
    for did, expected_doc in expected_dish_by_id.items():
        actual_doc = db_dish_by_id.get(did)
        if actual_doc != expected_doc:
            dish_mismatches.append(f"Mismatch on dish {did}")

    # Verify relationships & dataset specifics
    city_counts = dict(sorted(Counter(doc["city"] for doc in db_restaurants).items()))
    dishes_per_rest = Counter(doc["restaurant_id"] for doc in db_dishes)
    orphan_dishes = [doc["id"] for doc in db_dishes if doc["restaurant_id"] not in db_rest_by_id]
    spice_zero_count = sum(1 for doc in db_dishes if doc["spice_level"] == 0)
    injection_records = [
        {
            "id": rid,
            "name": db_rest_by_id[rid]["name"],
            "city": db_rest_by_id[rid]["city"],
            "description": db_rest_by_id[rid]["description"],
        }
        for rid in KNOWN_INJECTION_RESTAURANT_IDS
        if rid in db_rest_by_id
    ]
    intent_6 = next((i for i in dataset.intents if i.id == 6), None)

    checks = {
        "all_required_collections_present": len(missing_collections) == 0,
        "all_required_indexes_present": len(missing_indexes) == 0,
        "restaurants_count_120": len(db_restaurants) == 120 and len(db_rest_by_id) == 120,
        "dishes_count_3000": len(db_dishes) == 3000 and len(db_dish_by_id) == 3000,
        "twenty_restaurants_per_city": (
            len(city_counts) == 6 and all(count == 20 for count in city_counts.values())
        ),
        "twenty_five_dishes_per_restaurant": (
            len(dishes_per_rest) == 120 and all(count == 25 for count in dishes_per_rest.values())
        ),
        "zero_orphan_dishes": len(orphan_dishes) == 0,
        "exact_restaurant_field_parity": len(restaurant_mismatches) == 0,
        "exact_dish_field_parity": len(dish_mismatches) == 0,
        "spice_level_zero_preserved": spice_zero_count == 430,
        "all_eight_injections_preserved": len(injection_records) == 8,
        "forty_intents_accessible": len(dataset.intents) == 40,
        "intent_6_preserved_unmodified": bool(
            intent_6 and "Spice House 7" in intent_6.text
        ),
    }
    checks["all_passed"] = all(checks.values())

    return {
        "checks": checks,
        "missing_collections": missing_collections,
        "missing_indexes": missing_indexes,
        "city_counts": city_counts,
        "spice_zero_count": spice_zero_count,
        "injection_records_verified": [r["id"] for r in injection_records],
        "restaurant_mismatches_sample": restaurant_mismatches[:10],
        "dish_mismatches_sample": dish_mismatches[:10],
        "intents_count": len(dataset.intents),
    }
