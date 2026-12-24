"""Food-first dish discovery and catalog autocomplete routes."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query

from ..models import DietType, FoodMode, UserDocument
from ..schemas.commerce import CatalogSuggestionsResponse, DishDiscoveryResponse
from ..services import DishDiscoveryService
from .dependencies import get_current_user, get_dish_discovery_service

router = APIRouter(prefix="/api/dishes", tags=["dishes"])


@router.get("", response_model=DishDiscoveryResponse)
def discover_dishes(
    city: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    query: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    diet: Optional[DietType] = Query(default=None),
    food_mode: Optional[FoodMode] = Query(default=None),
    max_price: Optional[int] = Query(default=None, gt=0),
    min_rating: Optional[float] = Query(default=None, ge=0.0, le=5.0),
    max_eta: Optional[int] = Query(default=None, gt=0),
    is_open: Optional[bool] = Query(default=True),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    sort_by: Literal["popular", "rating", "quick", "price_asc", "relevance"] = Query(default="popular"),
    diverse: bool = Query(default=True),
    limit: int = Query(default=40, ge=1, le=120),
    skip: int = Query(default=0, ge=0),
    current_user: UserDocument = Depends(get_current_user),
    discovery_service: DishDiscoveryService = Depends(get_dish_discovery_service),
) -> DishDiscoveryResponse:
    """Return eligible food-first dishes matched to active food mode, allergies, city, and filters."""
    search_term = q if q is not None else query
    return discovery_service.discover_dishes(
        current_user.profile,
        city=city,
        query=search_term,
        category=category,
        cuisine=cuisine,
        diet=diet,
        food_mode=food_mode,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        is_open=is_open,
        min_spice=min_spice,
        max_spice=max_spice,
        sort_by=sort_by,
        diverse=diverse,
        limit=limit,
        skip=skip,
    )


@router.get("/suggestions", response_model=CatalogSuggestionsResponse)
def dish_suggestions(
    q: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
    current_user: UserDocument = Depends(get_current_user),
    discovery_service: DishDiscoveryService = Depends(get_dish_discovery_service),
) -> CatalogSuggestionsResponse:
    """Return autocomplete suggestions across real dishes, cuisines, and open restaurants."""
    return discovery_service.get_suggestions(
        current_user.profile,
        city=city or current_user.profile.city,
        query=q,
        limit=limit,
    )
