"""Restaurant catalog search, details, and menu retrieval routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from ..models import DietType, FoodMode, UserDocument
from ..schemas.commerce import (
    MenuResponse,
    RestaurantDetailResponse,
    RestaurantSearchResponse,
)
from ..services import MenuService, RestaurantSearchService, RestaurantService
from .dependencies import (
    get_current_user,
    get_menu_service,
    get_restaurant_search_service,
    get_restaurant_service,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("", response_model=RestaurantSearchResponse)
def search_restaurants(
    city: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    query: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    diet: Optional[DietType] = Query(default=None),
    food_mode: Optional[FoodMode] = Query(default=None),
    max_price: Optional[int] = Query(default=None, gt=0),
    min_rating: Optional[float] = Query(default=None, ge=0.0, le=5.0),
    max_eta: Optional[int] = Query(default=None, gt=0),
    is_open: Optional[bool] = Query(default=None),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_price_band: Optional[int] = Query(default=None, ge=1, le=4),
    limit: int = Query(default=50, ge=1, le=200),
    skip: int = Query(default=0, ge=0),
    current_user: UserDocument = Depends(get_current_user),
    search_service: RestaurantSearchService = Depends(get_restaurant_search_service),
) -> RestaurantSearchResponse:
    """Search restaurants using catalog data, ETA estimation, and authenticated dietary rules."""
    search_term = q if q is not None else query
    return search_service.search(
        current_user.profile,
        city=city,
        query=search_term,
        cuisine=cuisine,
        diet=diet,
        food_mode=food_mode,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        is_open=is_open,
        min_spice=min_spice,
        max_spice=max_spice,
        max_price_band=max_price_band,
        limit=limit,
        skip=skip,
    )


@router.get("/{restaurant_id}", response_model=RestaurantDetailResponse)
def get_restaurant_detail(
    restaurant_id: str,
    current_user: UserDocument = Depends(get_current_user),
    restaurant_service: RestaurantService = Depends(get_restaurant_service),
) -> RestaurantDetailResponse:
    """Retrieve a single restaurant by canonical ID."""
    return restaurant_service.get_restaurant(restaurant_id, current_user.profile)


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
def get_restaurant_menu(
    restaurant_id: str,
    diet: Optional[DietType] = Query(default=None),
    food_mode: Optional[FoodMode] = Query(default=None),
    max_price: Optional[int] = Query(default=None, gt=0),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    q: Optional[str] = Query(default=None),
    query: Optional[str] = Query(default=None),
    eligible_only: bool = Query(default=False),
    current_user: UserDocument = Depends(get_current_user),
    menu_service: MenuService = Depends(get_menu_service),
) -> MenuResponse:
    """Retrieve menu items for a restaurant with per-dish eligibility and ETA."""
    search_term = q if q is not None else query
    return menu_service.get_menu(
        restaurant_id,
        current_user.profile,
        diet=diet,
        food_mode=food_mode,
        max_price=max_price,
        min_spice=min_spice,
        max_spice=max_spice,
        query=search_term,
        eligible_only=eligible_only,
    )
