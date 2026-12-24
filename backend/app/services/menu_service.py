"""Menu retrieval and per-dish eligibility annotation service."""

from typing import List, Optional

from ..core.exceptions import NotFoundError
from ..models import DietType, FoodMode, UserProfile
from ..repositories import DishRepository, RestaurantRepository
from ..schemas.commerce import MenuDishItem, MenuResponse
from .eligibility_service import EligibilityService
from .eta_service import ETAService


class MenuService:
    """Retrieves a restaurant's menu annotated with eligibility and dish-level ETA."""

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

    def get_menu(
        self,
        restaurant_id: str,
        user_profile: UserProfile,
        *,
        diet: Optional[DietType] = None,
        food_mode: Optional[FoodMode] = None,
        max_price: Optional[int] = None,
        min_spice: Optional[int] = None,
        max_spice: Optional[int] = None,
        query: Optional[str] = None,
        eligible_only: bool = False,
    ) -> MenuResponse:
        """Retrieve dishes for `restaurant_id`, annotated with safety eligibility and ETA."""
        restaurant = self._restaurant_repo.get_by_id(restaurant_id)
        if restaurant is None:
            raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")

        all_dishes = self._dish_repo.list_by_restaurant(
            restaurant.id,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            query=query,
        )

        # Compute base travel time once for the restaurant, then add each dish's prep_minutes.
        base_eta = self._eta_service.estimate_eta(
            restaurant=restaurant,
            user_profile=user_profile,
            prep_minutes=0,
        )

        items: List[MenuDishItem] = []
        eligible_count = 0
        for dish in all_dishes:
            check = self._eligibility_service.check_dish(
                dish,
                user_profile,
                requested_diet=diet,
                requested_food_mode=food_mode,
            )
            if check.eligible:
                eligible_count += 1
            if eligible_only and not check.eligible:
                continue

            dish_eta = self._eta_service.estimate_eta(
                restaurant=restaurant,
                user_profile=user_profile,
                prep_minutes=dish.prep_minutes,
            )
            items.append(
                MenuDishItem.from_dish(
                    dish,
                    eligible=check.eligible,
                    ineligibility_reasons=check.reasons,
                    eta_minutes=dish_eta.eta_minutes,
                    eta_is_estimate=dish_eta.is_estimate,
                )
            )

        return MenuResponse(
            restaurant=restaurant,
            eta_assumption=base_eta.assumption,
            eta_is_estimate=base_eta.is_estimate,
            travel_minutes=base_eta.travel_minutes,
            distance_km=base_eta.distance_km,
            total_dishes=len(all_dishes),
            eligible_dishes=eligible_count,
            dishes=items,
        )
