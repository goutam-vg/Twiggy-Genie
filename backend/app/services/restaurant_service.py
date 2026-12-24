"""Restaurant details retrieval service."""

from ..core.exceptions import NotFoundError
from ..models import UserProfile
from ..repositories import DishRepository, RestaurantRepository
from ..schemas.commerce import RestaurantDetailResponse
from .eligibility_service import EligibilityService
from .eta_service import ETAService


class RestaurantService:
    """Retrieves individual restaurant records by canonical ID with ETA and dish summary."""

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

    def get_restaurant(
        self,
        restaurant_id: str,
        user_profile: UserProfile,
    ) -> RestaurantDetailResponse:
        """Fetch restaurant details by canonical `restaurant_id` (`R001`-`R120`)."""
        restaurant = self._restaurant_repo.get_by_id(restaurant_id)
        if restaurant is None:
            raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")

        dishes = self._dish_repo.list_by_restaurant(restaurant.id)
        eligible_dishes = self._eligibility_service.filter_eligible_dishes(dishes, user_profile)
        rep_prep = (
            min(d.prep_minutes for d in eligible_dishes)
            if eligible_dishes
            else (min(d.prep_minutes for d in dishes) if dishes else 15)
        )
        eta = self._eta_service.estimate_eta(
            restaurant=restaurant,
            user_profile=user_profile,
            prep_minutes=rep_prep,
        )
        return RestaurantDetailResponse(
            restaurant=restaurant,
            eta=eta,
            eligible_dish_count=len(eligible_dishes),
            total_dish_count=len(dishes),
        )
