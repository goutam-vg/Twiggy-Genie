"""Repository for the `dishes` collection."""

import re
from typing import Any, Dict, Iterable, List, Optional

from pymongo import ASCENDING, DESCENDING

from ..database.collections import CollectionName
from ..models import DishDocument, VegType
from .base import BaseRepository


class DishRepository(BaseRepository[DishDocument]):
    """Data access layer for official Twiggy dishes (`D0001`-`D3000`)."""

    collection_name = CollectionName.DISHES.value
    model_cls = DishDocument

    def get_by_id(self, dish_id: str) -> Optional[DishDocument]:
        """Return a dish strictly by unique ID (`D0001`-`D3000`)."""
        return self.find_one({"id": dish_id})

    def get_by_ids(self, dish_ids: Iterable[str]) -> List[DishDocument]:
        """Return dishes matching a collection of unique dish IDs."""
        ids = list(dict.fromkeys(dish_ids))
        if not ids:
            return []
        return self.find_many({"id": {"$in": ids}}, sort=[("id", ASCENDING)])

    def list_by_restaurant(
        self,
        restaurant_id: str,
        *,
        allowed_veg_types: Optional[List[VegType]] = None,
        jain_only: Optional[bool] = None,
        excluded_allergens: Optional[List[str]] = None,
        max_price: Optional[int] = None,
        min_spice: Optional[int] = None,
        max_spice: Optional[int] = None,
        query: Optional[str] = None,
    ) -> List[DishDocument]:
        """Retrieve a restaurant's menu filtered by dietary, allergen, and price constraints."""
        return self.search(
            restaurant_ids=[restaurant_id],
            allowed_veg_types=allowed_veg_types,
            jain_only=jain_only,
            excluded_allergens=excluded_allergens,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            query=query,
            limit=0,
        )

    def search(
        self,
        *,
        restaurant_ids: Optional[List[str]] = None,
        allowed_veg_types: Optional[List[VegType]] = None,
        jain_only: Optional[bool] = None,
        excluded_allergens: Optional[List[str]] = None,
        max_price: Optional[int] = None,
        min_spice: Optional[int] = None,
        max_spice: Optional[int] = None,
        query: Optional[str] = None,
        limit: int = 100,
    ) -> List[DishDocument]:
        """Query dishes across restaurants with dietary, allergen, spice, and budget filters."""
        mongo_filter: Dict[str, Any] = {}
        if restaurant_ids is not None:
            if not restaurant_ids:
                return []
            mongo_filter["restaurant_id"] = {"$in": restaurant_ids}
        if allowed_veg_types is not None:
            mongo_filter["veg_type"] = {"$in": [v.value for v in allowed_veg_types]}
        if jain_only:
            mongo_filter["jain_friendly"] = True
        if excluded_allergens:
            normalized = [a.strip().lower() for a in excluded_allergens if a and a.strip()]
            if normalized:
                mongo_filter["allergens"] = {"$nin": normalized}
        if max_price is not None:
            mongo_filter["price"] = {"$lte": max_price}
        if min_spice is not None or max_spice is not None:
            spice_filter: Dict[str, int] = {}
            if min_spice is not None:
                spice_filter["$gte"] = min_spice
            if max_spice is not None:
                spice_filter["$lte"] = max_spice
            mongo_filter["spice_level"] = spice_filter
        if query and query.strip():
            mongo_filter["name"] = {"$regex": re.escape(query.strip()), "$options": "i"}

        return self.find_many(
            mongo_filter,
            sort=[("rating", DESCENDING), ("price", ASCENDING), ("id", ASCENDING)],
            limit=limit,
        )
