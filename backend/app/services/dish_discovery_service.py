"""Food-first dish discovery, ranking, search suggestions, and curated image-key mapping."""

import re
from typing import Dict, List, Optional, Tuple

from ..core.dish_images import base_dish_name, canonical_dish_image_key
from ..models import DietType, DishDocument, FoodMode, RestaurantDocument, UserProfile, VegType
from ..repositories import DishRepository, RestaurantRepository
from ..schemas.commerce import (
    CatalogSuggestionsResponse,
    DiscoveredDishItem,
    DishDiscoveryResponse,
    SearchSuggestionItem,
)
from .eligibility_service import (
    EligibilityService,
    allowed_veg_types_for_mode,
    effective_food_mode,
)
from .eta_service import ETAService
from .restaurant_search_service import RestaurantSearchService

_CATEGORY_KEYWORDS: Dict[str, Tuple[Optional[str], Tuple[str, ...]]] = {
    "biryani": ("Biryani", ("biryani",)),
    "south indian": ("South Indian", ("dosa", "idli", "vada", "upma", "sambar", "chettinad", "lemon rice")),
    "north indian": ("North Indian", ("paneer", "butter chicken", "dal makhani", "chole", "paratha", "rogan josh", "jeera rice")),
    "chinese": ("Chinese", ("noodles", "fried rice", "manchurian", "chilli paneer", "kung pao")),
    "street food": ("Street Food", ("puri", "pav bhaji", "vada pav", "dabeli", "kathi roll", "chaat")),
    "seafood": ("Seafood", ("prawn", "fish", "crab", "coastal")),
    "healthy": ("Healthy", ("salad", "quinoa", "millet", "khichdi", "sprouts", "grilled chicken bowl")),
    "healthy food": ("Healthy", ("salad", "quinoa", "millet", "khichdi", "sprouts", "grilled chicken bowl")),
    "desserts": ("Desserts", ("jamun", "rasmalai", "brownie", "custard", "chikki")),
    "paneer": (None, ("paneer",)),
    "snacks": (None, ("vada pav", "dabeli", "bhel puri", "pani puri", "medu vada", "kathi roll", "chilli paneer", "manchurian", "brownie", "chikki")),
}


class DishDiscoveryService:
    """Food-first dish discovery, relevance ranking, and live autocomplete suggestions."""

    def __init__(
        self,
        *,
        restaurant_repo: RestaurantRepository,
        dish_repo: DishRepository,
        eta_service: ETAService,
        eligibility_service: EligibilityService,
        restaurant_search_service: RestaurantSearchService,
    ) -> None:
        self._restaurant_repo = restaurant_repo
        self._dish_repo = dish_repo
        self._eta_service = eta_service
        self._eligibility_service = eligibility_service
        self._restaurant_search_service = restaurant_search_service

    def discover_dishes(
        self,
        user_profile: UserProfile,
        *,
        city: Optional[str] = None,
        query: Optional[str] = None,
        category: Optional[str] = None,
        cuisine: Optional[str] = None,
        diet: Optional[DietType] = None,
        food_mode: Optional[FoodMode] = None,
        max_price: Optional[int] = None,
        min_rating: Optional[float] = None,
        max_eta: Optional[int] = None,
        is_open: Optional[bool] = True,
        min_spice: Optional[int] = None,
        max_spice: Optional[int] = None,
        sort_by: str = "popular",
        diverse: bool = True,
        limit: int = 40,
        skip: int = 0,
    ) -> DishDiscoveryResponse:
        """Return safe, ETA-enriched catalog dishes prioritized ahead of secondary restaurant matches."""
        if city is not None and city.strip().lower() == "all":
            target_city = None
        else:
            target_city = city.strip() if city and city.strip() else user_profile.city
        active_mode = effective_food_mode(
            user_profile,
            requested_diet=diet,
            requested_food_mode=food_mode,
        )
        allowed_vegs = allowed_veg_types_for_mode(active_mode)

        restaurants = self._restaurant_repo.search(
            city=target_city,
            cuisine=cuisine,
            is_open=is_open,
            limit=0,
        )
        rest_by_id: Dict[str, RestaurantDocument] = {r.id: r for r in restaurants}
        if not rest_by_id:
            return DishDiscoveryResponse(
                total=0,
                applied_food_mode=active_mode.value,
                saved_default_diet=user_profile.diet.value,
                applied_allergens=list(user_profile.allergens),
                dishes=[],
                matching_restaurants=[],
            )

        candidates = self._dish_repo.search(
            restaurant_ids=list(rest_by_id.keys()),
            allowed_veg_types=allowed_vegs,
            jain_only=(active_mode == FoodMode.JAIN),
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            limit=0,
        )

        # Compute base travel ETA per restaurant once so dish-level ETAs are fast and exact.
        base_eta_by_rest = {
            rid: self._eta_service.estimate_eta(
                restaurant=rest,
                user_profile=user_profile,
                prep_minutes=0,
            )
            for rid, rest in rest_by_id.items()
        }

        cat_key = category.strip().lower() if category and category.strip() else None
        cat_rule = _CATEGORY_KEYWORDS.get(cat_key) if cat_key else None

        q_clean = query.strip() if query and query.strip() else None
        q_lower = q_clean.lower() if q_clean else None
        q_tokens = [tok for tok in re.split(r"\s+", q_lower) if tok] if q_lower else []

        scored: List[tuple[tuple, DiscoveredDishItem]] = []
        for dish in candidates:
            rest = rest_by_id.get(dish.restaurant_id)
            if rest is None:
                continue
            if min_rating is not None and dish.rating < min_rating:
                continue
            if not self._eligibility_service.check_dish(
                dish,
                user_profile,
                requested_diet=diet,
                requested_food_mode=food_mode,
            ).eligible:
                continue

            if cat_key:
                dish_l = dish.name.lower()
                rest_c = rest.cuisine.lower()
                if cat_rule is not None:
                    expected_cuisine, kws = cat_rule
                    matched_cuisine = expected_cuisine is not None and rest_c == expected_cuisine.lower()
                    matched_kw = any(kw in dish_l for kw in kws)
                    if not (matched_cuisine or matched_kw):
                        continue
                elif cat_key not in rest_c and cat_key not in dish_l:
                    continue

            base_eta = base_eta_by_rest[rest.id]
            eta_minutes = max(1, int(round(dish.prep_minutes + base_eta.travel_minutes)))
            if max_eta is not None and eta_minutes > max_eta:
                continue

            match_score = 0
            if q_lower:
                d_low = dish.name.lower()
                r_name = rest.name.lower()
                r_cuisine = rest.cuisine.lower()
                if q_lower in d_low:
                    match_score += 120
                    if d_low.startswith(q_lower):
                        match_score += 20
                elif q_tokens and all(tok in d_low for tok in q_tokens):
                    match_score += 80
                elif q_tokens and any(tok in d_low for tok in q_tokens):
                    match_score += 35

                if q_lower in r_cuisine:
                    match_score += 30
                elif q_tokens and any(tok in r_cuisine for tok in q_tokens):
                    match_score += 15

                if q_lower in r_name:
                    match_score += 20
                elif q_tokens and any(tok in r_name for tok in q_tokens):
                    match_score += 10

                if "spicy" in q_tokens and dish.spice_level >= 3:
                    match_score += 25
                if any(w in q_tokens for w in ("quick", "fast")) and eta_minutes <= 30:
                    match_score += 20
                if "snack" in q_lower or "snacks" in q_tokens:
                    if any(kw in d_low for kw in _CATEGORY_KEYWORDS["snacks"][1]):
                        match_score += 30

                if match_score == 0:
                    continue

            mode_priority = 0
            if active_mode == FoodMode.NONVEG and dish.veg_type == VegType.NONVEG:
                mode_priority = 2
            elif active_mode == FoodMode.EGG and dish.veg_type == VegType.EGG:
                mode_priority = 2
            elif active_mode == FoodMode.ALL and dish.veg_type == VegType.NONVEG:
                mode_priority = 1

            item = DiscoveredDishItem(
                id=dish.id,
                name=dish.name,
                price=dish.price,
                veg_type=dish.veg_type.value,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens),
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                eligible=True,
                eta_minutes=eta_minutes,
                eta_is_estimate=base_eta.is_estimate,
                distance_km=base_eta.distance_km,
                restaurant_id=rest.id,
                restaurant_name=rest.name,
                restaurant_city=rest.city,
                restaurant_cuisine=rest.cuisine,
                restaurant_rating=rest.rating,
                restaurant_is_open=rest.is_open,
                restaurant_price_band=rest.price_band,
                image_key=canonical_dish_image_key(dish.name, rest.cuisine),
            )

            if sort_by == "quick":
                sort_key = (-match_score, -mode_priority, eta_minutes, -dish.rating, dish.price, dish.id)
            elif sort_by == "price_asc":
                sort_key = (-match_score, -mode_priority, dish.price, -dish.rating, eta_minutes, dish.id)
            elif sort_by == "rating":
                sort_key = (-match_score, -mode_priority, -dish.rating, -rest.rating, dish.price, dish.id)
            else:
                sort_key = (-match_score, -mode_priority, -dish.rating, -rest.rating, eta_minutes, dish.id)
            scored.append((sort_key, item))

        scored.sort(key=lambda pair: pair[0])
        ordered_items = [pair[1] for pair in scored]

        # When browsing Home feeds without a narrow search term, showcase distinct visual dishes in row 1.
        if diverse and not q_lower:
            tier_unique_visual: List[DiscoveredDishItem] = []
            tier_secondary: List[DiscoveredDishItem] = []
            overflow: List[DiscoveredDishItem] = []
            seen_rest_base: set[tuple[str, str]] = set()
            seen_image_keys: set[str] = set()
            base_counts: Dict[str, int] = {}
            for item in ordered_items:
                bname = base_dish_name(item.name).lower()
                rb = (item.restaurant_id, bname)
                if item.image_key not in seen_image_keys and bname not in base_counts and rb not in seen_rest_base:
                    seen_image_keys.add(item.image_key)
                    seen_rest_base.add(rb)
                    base_counts[bname] = 1
                    tier_unique_visual.append(item)
                elif rb not in seen_rest_base and base_counts.get(bname, 0) < 2:
                    seen_rest_base.add(rb)
                    base_counts[bname] = base_counts.get(bname, 0) + 1
                    tier_secondary.append(item)
                else:
                    overflow.append(item)
            ordered_items = tier_unique_visual + tier_secondary + overflow

        total = len(ordered_items)
        paged = ordered_items[skip : skip + limit] if limit > 0 else ordered_items[skip:]

        matching_restaurants = []
        if q_lower or cuisine or category:
            cat_cuisine = cat_rule[0] if cat_rule else cuisine
            rest_res = self._restaurant_search_service.search(
                user_profile,
                city=target_city,
                query=q_clean,
                cuisine=cat_cuisine or cuisine,
                diet=diet,
                food_mode=food_mode,
                max_price=max_price,
                max_eta=max_eta,
                is_open=is_open,
                min_spice=min_spice,
                max_spice=max_spice,
                limit=8,
            )
            matching_restaurants = rest_res.restaurants

        return DishDiscoveryResponse(
            total=total,
            applied_food_mode=active_mode.value,
            saved_default_diet=user_profile.diet.value,
            applied_allergens=list(user_profile.allergens),
            dishes=paged,
            matching_restaurants=matching_restaurants,
        )

    def get_suggestions(
        self,
        user_profile: UserProfile,
        *,
        city: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 8,
    ) -> CatalogSuggestionsResponse:
        """Return unique dish, cuisine, and restaurant autocomplete suggestions from real data."""
        q_clean = query.strip() if query and query.strip() else ""
        q_lower = q_clean.lower()
        target_city = city.strip() if city and city.strip() else user_profile.city
        active_mode = effective_food_mode(user_profile)
        allowed_vegs = allowed_veg_types_for_mode(active_mode)

        restaurants = self._restaurant_repo.search(city=target_city, is_open=True, limit=0)
        rest_by_id = {r.id: r for r in restaurants}
        dishes = self._dish_repo.search(
            restaurant_ids=list(rest_by_id.keys()),
            allowed_veg_types=allowed_vegs,
            jain_only=(active_mode == FoodMode.JAIN),
            limit=0,
        )

        suggestions: List[SearchSuggestionItem] = []
        seen_labels: set[tuple[str, str]] = set()

        # 1. Matching dish base names first
        for dish in dishes:
            rest = rest_by_id.get(dish.restaurant_id)
            if rest is None:
                continue
            if not self._eligibility_service.check_dish(dish, user_profile).eligible:
                continue
            bname = base_dish_name(dish.name)
            if q_lower and q_lower not in bname.lower() and q_lower not in rest.cuisine.lower():
                continue
            key = ("dish", bname.lower())
            if key in seen_labels:
                continue
            seen_labels.add(key)
            suggestions.append(
                SearchSuggestionItem(
                    kind="dish",
                    label=bname,
                    subtitle=f"{rest.cuisine} • from ₹{dish.price}",
                )
            )
            if len(suggestions) >= limit:
                return CatalogSuggestionsResponse(suggestions=suggestions)

        # 2. Matching cuisines
        for rest in restaurants:
            c_key = ("cuisine", rest.cuisine.lower())
            if c_key in seen_labels:
                continue
            if q_lower and q_lower not in rest.cuisine.lower():
                continue
            seen_labels.add(c_key)
            suggestions.append(
                SearchSuggestionItem(
                    kind="cuisine",
                    label=rest.cuisine,
                    subtitle=f"Explore {rest.cuisine} in {target_city}",
                )
            )
            if len(suggestions) >= limit:
                return CatalogSuggestionsResponse(suggestions=suggestions)

        # 3. Matching restaurant names
        for rest in restaurants:
            r_key = ("restaurant", rest.name.lower())
            if r_key in seen_labels:
                continue
            if q_lower and q_lower not in rest.name.lower():
                continue
            seen_labels.add(r_key)
            suggestions.append(
                SearchSuggestionItem(
                    kind="restaurant",
                    label=rest.name,
                    subtitle=f"{rest.cuisine} • {rest.city}",
                    restaurant_id=rest.id,
                )
            )
            if len(suggestions) >= limit:
                break

        return CatalogSuggestionsResponse(suggestions=suggestions)
