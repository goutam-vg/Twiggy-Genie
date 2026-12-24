"""Restaurant search service combining catalog, diet, price, spice, and ETA filters."""

from typing import List, Optional

from ..models import DietType, DishDocument, FoodMode, UserProfile
from ..repositories import DishRepository, RestaurantRepository
from ..schemas.commerce import RestaurantSearchResponse, RestaurantSummary
from .eligibility_service import (
    EligibilityService,
    allowed_veg_types_for_mode,
    effective_food_mode,
)
from .eta_service import ETAService


class RestaurantSearchService:
    """Searches restaurants using real catalog data and authenticated safety constraints."""

    def __init__(
        self,
        *,
        restaurant_repo: RestaurantRepository,
        dish_repo: DishRepository,
        eta_service: ETAService,
        eligibility_service: EligibilityService,
    ) -> None:
        self._restaurant_repo = restaurant_repo
        self._dish_repo = dish_repo
        self._eta_service = eta_service
        self._eligibility_service = eligibility_service

    def search(
        self,
        user_profile: UserProfile,
        *,
        city: Optional[str] = None,
        query: Optional[str] = None,
        cuisine: Optional[str] = None,
        diet: Optional[DietType] = None,
        food_mode: Optional[FoodMode] = None,
        max_price: Optional[int] = None,
        min_rating: Optional[float] = None,
        max_eta: Optional[int] = None,
        is_open: Optional[bool] = None,
        min_spice: Optional[int] = None,
        max_spice: Optional[int] = None,
        max_price_band: Optional[int] = None,
        limit: int = 50,
        skip: int = 0,
    ) -> RestaurantSearchResponse:
        """Filter restaurants across city, cuisine, rating, availability, price, diet, spice, and ETA."""
        # Fetch candidate restaurants matching restaurant-level attributes (ignoring description).
        candidates = self._restaurant_repo.search(
            city=city,
            cuisine=cuisine,
            query=None,  # Handled below across name, cuisine, and dish names (never description)
            is_open=is_open,
            min_rating=min_rating,
            max_price_band=max_price_band,
            limit=0,
            skip=0,
        )
        if not candidates:
            return RestaurantSearchResponse(total=0, restaurants=[])

        active_mode = effective_food_mode(
            user_profile,
            requested_diet=diet,
            requested_food_mode=food_mode,
        )
        allowed_vegs = allowed_veg_types_for_mode(active_mode)
        candidate_ids = [r.id for r in candidates]

        candidate_dishes = self._dish_repo.search(
            restaurant_ids=candidate_ids,
            allowed_veg_types=allowed_vegs,
            jain_only=(active_mode == FoodMode.JAIN),
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            limit=0,
        )
        dishes_by_rest: dict[str, List[DishDocument]] = {}
        for dish in candidate_dishes:
            if self._eligibility_service.check_dish(
                dish,
                user_profile,
                requested_diet=diet,
                requested_food_mode=food_mode,
            ).eligible:
                dishes_by_rest.setdefault(dish.restaurant_id, []).append(dish)

        q_lower = query.strip().lower() if query and query.strip() else None
        matched: List[RestaurantSummary] = []

        for restaurant in candidates:
            eligible_dishes = dishes_by_rest.get(restaurant.id, [])
            if not eligible_dishes:
                continue

            if q_lower:
                rest_matches = (
                    q_lower in restaurant.name.lower() or q_lower in restaurant.cuisine.lower()
                )
                matching_dishes = (
                    eligible_dishes
                    if rest_matches
                    else [d for d in eligible_dishes if q_lower in d.name.lower()]
                )
                if not matching_dishes:
                    continue
            else:
                matching_dishes = eligible_dishes

            # Compute ETA bounds across matching eligible dishes.
            prep_times = [d.prep_minutes for d in matching_dishes]
            min_prep = min(prep_times)
            max_prep = max(prep_times)

            min_eta_obj = self._eta_service.estimate_eta(
                restaurant=restaurant,
                user_profile=user_profile,
                prep_minutes=min_prep,
            )
            max_eta_obj = self._eta_service.estimate_eta(
                restaurant=restaurant,
                user_profile=user_profile,
                prep_minutes=max_prep,
            )

            if max_eta is not None:
                # Keep restaurant if at least one matching eligible dish arrives within max_eta.
                if min_eta_obj.eta_minutes > max_eta:
                    continue

            matched.append(
                RestaurantSummary(
                    id=restaurant.id,
                    name=restaurant.name,
                    city=restaurant.city,
                    cuisine=restaurant.cuisine,
                    description=restaurant.description,
                    lat=restaurant.lat,
                    lng=restaurant.lng,
                    rating=restaurant.rating,
                    open_hours=restaurant.open_hours,
                    is_open=restaurant.is_open,
                    price_band=restaurant.price_band,
                    estimated_eta_minutes=min_eta_obj.eta_minutes,
                    eta_range_minutes=[min_eta_obj.eta_minutes, max_eta_obj.eta_minutes],
                    eta_is_estimate=min_eta_obj.is_estimate,
                    eta_assumption=min_eta_obj.assumption,
                    distance_km=min_eta_obj.distance_km,
                    eligible_dish_count=len(matching_dishes),
                    min_eligible_price=min(d.price for d in matching_dishes),
                )
            )

        total = len(matched)
        paged = matched[skip : skip + limit] if limit > 0 else matched[skip:]
        return RestaurantSearchResponse(total=total, restaurants=paged)
