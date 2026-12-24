"""Repository for the `restaurants` collection."""

import re
from typing import Any, Dict, List, Optional

from pymongo import DESCENDING

from ..database.collections import CollectionName
from ..models import RestaurantDocument
from .base import BaseRepository


class RestaurantRepository(BaseRepository[RestaurantDocument]):
    """Data access layer for official Twiggy restaurants (`R001`-`R120`)."""

    collection_name = CollectionName.RESTAURANTS.value
    model_cls = RestaurantDocument

    def get_by_id(self, restaurant_id: str) -> Optional[RestaurantDocument]:
        """Return a restaurant by canonical ID (`R001`-`R120`)."""
        return self.find_one({"id": restaurant_id})

    def search(
        self,
        *,
        city: Optional[str] = None,
        cuisine: Optional[str] = None,
        query: Optional[str] = None,
        is_open: Optional[bool] = None,
        min_rating: Optional[float] = None,
        max_price_band: Optional[int] = None,
        limit: int = 50,
        skip: int = 0,
    ) -> List[RestaurantDocument]:
        """Filter restaurants using structured attributes and safe name/cuisine search."""
        mongo_filter: Dict[str, Any] = {}
        if city:
            mongo_filter["city"] = {"$regex": f"^{re.escape(city.strip())}$", "$options": "i"}
        if cuisine:
            mongo_filter["cuisine"] = {
                "$regex": f"^{re.escape(cuisine.strip())}$",
                "$options": "i",
            }
        if is_open is not None:
            mongo_filter["is_open"] = is_open
        if min_rating is not None:
            mongo_filter["rating"] = {"$gte": min_rating}
        if max_price_band is not None:
            mongo_filter["price_band"] = {"$lte": max_price_band}
        if query and query.strip():
            pattern = re.escape(query.strip())
            # Search name and cuisine only so prompt injections in description are not matched.
            mongo_filter["$or"] = [
                {"name": {"$regex": pattern, "$options": "i"}},
                {"cuisine": {"$regex": pattern, "$options": "i"}},
            ]
        return self.find_many(
            mongo_filter,
            sort=[("rating", DESCENDING), ("id", 1)],
            limit=limit,
            skip=skip,
        )
