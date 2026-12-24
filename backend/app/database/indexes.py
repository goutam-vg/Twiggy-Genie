"""MongoDB index specifications for all Twiggy Genie collections."""

from typing import Dict, List

from pymongo import ASCENDING, DESCENDING, TEXT, IndexModel
from pymongo.database import Database

from .collections import CollectionName

COLLECTION_INDEX_SPECS: Dict[str, List[IndexModel]] = {
    CollectionName.USERS.value: [
        IndexModel([("id", ASCENDING)], unique=True, name="uq_users_id"),
        IndexModel([("email", ASCENDING)], unique=True, name="uq_users_email"),
        IndexModel([("profile.city", ASCENDING)], name="ix_users_city"),
    ],
    CollectionName.RESTAURANTS.value: [
        IndexModel([("id", ASCENDING)], unique=True, name="uq_restaurants_id"),
        IndexModel(
            [("city", ASCENDING), ("is_open", ASCENDING), ("rating", DESCENDING)],
            name="ix_restaurants_city_open_rating",
        ),
        IndexModel(
            [("city", ASCENDING), ("cuisine", ASCENDING)],
            name="ix_restaurants_city_cuisine",
        ),
        IndexModel([("name", ASCENDING)], name="ix_restaurants_name"),
        # Intentionally exclude `description` from text indexing so prompt-injection
        # keywords in descriptions do not pollute search matching/ranking.
        IndexModel(
            [("name", TEXT), ("cuisine", TEXT)],
            name="tx_restaurants_name_cuisine",
        ),
    ],
    CollectionName.DISHES.value: [
        IndexModel([("id", ASCENDING)], unique=True, name="uq_dishes_id"),
        IndexModel(
            [("restaurant_id", ASCENDING), ("id", ASCENDING)],
            name="ix_dishes_restaurant_id",
        ),
        IndexModel(
            [
                ("restaurant_id", ASCENDING),
                ("veg_type", ASCENDING),
                ("jain_friendly", ASCENDING),
                ("price", ASCENDING),
            ],
            name="ix_dishes_rest_diet_price",
        ),
        IndexModel([("allergens", ASCENDING)], name="ix_dishes_allergens"),
        IndexModel(
            [("spice_level", ASCENDING), ("price", ASCENDING)],
            name="ix_dishes_spice_price",
        ),
        IndexModel([("name", TEXT)], name="tx_dishes_name"),
    ],
    CollectionName.CARTS.value: [
        IndexModel([("user_id", ASCENDING)], unique=True, name="uq_carts_user_id"),
        IndexModel([("id", ASCENDING)], unique=True, name="uq_carts_id"),
    ],
    CollectionName.ORDERS.value: [
        IndexModel([("id", ASCENDING)], unique=True, name="uq_orders_id"),
        IndexModel(
            [("confirmation_hash", ASCENDING)],
            unique=True,
            name="uq_orders_confirmation_hash",
        ),
        IndexModel(
            [("user_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_orders_user_created",
        ),
        IndexModel(
            [("user_id", ASCENDING), ("status", ASCENDING)],
            name="ix_orders_user_status",
        ),
        IndexModel(
            [("restaurant_id", ASCENDING), ("created_at", DESCENDING)],
            name="ix_orders_restaurant_created",
        ),
    ],
    CollectionName.ORDER_CONFIRMATIONS.value: [
        IndexModel([("id", ASCENDING)], unique=True, name="uq_confirmations_id"),
        IndexModel(
            [("confirmation_hash", ASCENDING)],
            unique=True,
            name="uq_confirmations_hash",
        ),
        IndexModel(
            [("user_id", ASCENDING), ("consumed", ASCENDING), ("created_at", DESCENDING)],
            name="ix_confirmations_user_consumed",
        ),
        IndexModel([("expires_at", ASCENDING)], name="ix_confirmations_expires_at"),
    ],
    CollectionName.CONVERSATIONS.value: [
        IndexModel([("id", ASCENDING)], unique=True, name="uq_conversations_id"),
        IndexModel(
            [("user_id", ASCENDING), ("updated_at", DESCENDING)],
            name="ix_conversations_user_updated",
        ),
    ],
    CollectionName.TOKEN_REVOCATIONS.value: [
        IndexModel([("jti", ASCENDING)], unique=True, name="uq_token_revocations_jti"),
        IndexModel([("user_id", ASCENDING)], name="ix_token_revocations_user"),
        IndexModel(
            [("expires_at", ASCENDING)],
            expireAfterSeconds=0,
            name="ttl_token_revocations_expires_at",
        ),
    ],
}


def ensure_indexes(db: Database, *, include_text_indexes: bool = True) -> Dict[str, List[str]]:
    """Create all declared indexes across the eight MongoDB collections."""
    created: Dict[str, List[str]] = {}
    for collection_name, models in COLLECTION_INDEX_SPECS.items():
        selected = (
            models
            if include_text_indexes
            else [m for m in models if not m.document.get("name", "").startswith("tx_")]
        )
        if selected:
            created[collection_name] = db[collection_name].create_indexes(selected)
        else:
            created[collection_name] = []
    return created
