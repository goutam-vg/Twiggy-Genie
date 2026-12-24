"""Authoritative dietary and allergen eligibility enforcement service."""

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

from ..models import DietType, DishDocument, FoodMode, UserProfile, VegType

ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "tree-nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "eggs": "egg",
    "milk": "dairy",
    "lactose": "dairy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "wheat": "gluten",
    "shellfish": "shellfish",
    "shellfishes": "shellfish",
    "crustacean": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
}

AMBIGUOUS_ALLERGEN_MARKERS = frozenset(
    {
        "unknown",
        "unspecified",
        "not_specified",
        "not specified",
        "ambiguous",
        "unverified",
        "missing",
        "may_contain",
        "may contain",
        "traces",
        "n/a",
        "na",
        "?",
    }
)


@dataclass(frozen=True)
class EligibilityResult:
    """Result of checking a dish against an authenticated user's profile."""

    eligible: bool
    reasons: List[str]


def normalize_allergen_name(raw: str) -> str:
    """Normalize an allergen identifier to canonical lowercase form."""
    cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
    # Check both spaced and underscored keys in ALLERGEN_ALIASES
    spaced = raw.strip().lower()
    if spaced in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[spaced]
    if cleaned in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[cleaned]
    return cleaned


def normalize_allergens(values: Optional[Iterable[str]]) -> List[str]:
    """Normalize and deduplicate an allergen collection."""
    if values is None:
        return []
    seen = set()
    result: List[str] = []
    for item in values:
        if not item or not item.strip():
            continue
        norm = normalize_allergen_name(item)
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result


def allowed_veg_types_for_diet(diet: DietType) -> List[VegType]:
    """Return allowed `VegType` values for a dietary profile."""
    if diet == DietType.VEG:
        return [VegType.VEG]
    if diet == DietType.JAIN:
        return [VegType.VEG]
    if diet == DietType.EGGETARIAN:
        return [VegType.VEG, VegType.EGG]
    return [VegType.VEG, VegType.EGG, VegType.NONVEG]


_MODE_STRICTNESS_RANK = {
    FoodMode.JAIN: 3,
    FoodMode.VEG: 2,
    FoodMode.EGG: 1,
    FoodMode.NONVEG: 0,
    FoodMode.ALL: 0,
}


def diet_to_food_mode(diet: DietType) -> FoodMode:
    """Map a saved `DietType` profile preference to its corresponding `FoodMode`."""
    if diet == DietType.EGGETARIAN:
        return FoodMode.EGG
    if diet == DietType.JAIN:
        return FoodMode.JAIN
    if diet == DietType.VEG:
        return FoodMode.VEG
    return FoodMode.NONVEG


def allowed_veg_types_for_mode(mode: FoodMode) -> List[VegType]:
    """Return allowed `VegType` values for an active `FoodMode`."""
    if mode in {FoodMode.VEG, FoodMode.JAIN}:
        return [VegType.VEG]
    if mode == FoodMode.EGG:
        return [VegType.VEG, VegType.EGG]
    return [VegType.VEG, VegType.EGG, VegType.NONVEG]


def effective_food_mode(
    user_profile: UserProfile,
    *,
    requested_diet: Optional[DietType] = None,
    requested_food_mode: Optional[FoodMode] = None,
) -> FoodMode:
    """Resolve effective food mode from authenticated state; optional query params can only narrow it."""
    base_mode = (
        user_profile.active_food_mode
        if user_profile.active_food_mode is not None
        else diet_to_food_mode(user_profile.diet)
    )
    candidate: Optional[FoodMode] = requested_food_mode
    if candidate is None and requested_diet is not None:
        candidate = diet_to_food_mode(requested_diet)
    if candidate is None:
        return base_mode
    if _MODE_STRICTNESS_RANK[candidate] > _MODE_STRICTNESS_RANK[base_mode]:
        return candidate
    if _MODE_STRICTNESS_RANK[candidate] == _MODE_STRICTNESS_RANK[base_mode]:
        return candidate
    return base_mode


def effective_diet(profile_diet: DietType, requested_diet: Optional[DietType]) -> DietType:
    """Return the stricter of the authenticated profile diet and an optional filter diet."""
    if requested_diet is None:
        return profile_diet
    # Strictness ranking: jain > veg > eggetarian > nonveg
    rank = {
        DietType.JAIN: 3,
        DietType.VEG: 2,
        DietType.EGGETARIAN: 1,
        DietType.NONVEG: 0,
    }
    return requested_diet if rank[requested_diet] >= rank[profile_diet] else profile_diet


class EligibilityService:
    """Evaluates dish compatibility with user dietary and allergen restrictions."""

    def check_dish(
        self,
        dish: DishDocument,
        user_profile: UserProfile,
        *,
        requested_diet: Optional[DietType] = None,
        requested_food_mode: Optional[FoodMode] = None,
    ) -> EligibilityResult:
        """Check whether `dish` satisfies authenticated active food mode / diet and allergen rules."""
        reasons: List[str] = []
        active_mode = effective_food_mode(
            user_profile,
            requested_diet=requested_diet,
            requested_food_mode=requested_food_mode,
        )
        allowed_vegs = allowed_veg_types_for_mode(active_mode)

        if dish.veg_type not in allowed_vegs:
            reasons.append(
                f"Dish does not match your current '{active_mode.value}' food selection."
            )
        if active_mode == FoodMode.JAIN and not dish.jain_friendly:
            reasons.append("Dish is not compatible with Jain food selection.")

        restricted_allergens = normalize_allergens(user_profile.allergens)
        if restricted_allergens:
            if dish.allergens is None:
                reasons.append("Allergen information is missing; dish cannot be verified safe.")
            else:
                dish_allergens_raw = [a.strip().lower() for a in dish.allergens if a is not None]
                if any(
                    not a or a in AMBIGUOUS_ALLERGEN_MARKERS or "unknown" in a or "may contain" in a
                    for a in dish_allergens_raw
                ):
                    reasons.append(
                        "Allergen information is ambiguous; dish cannot be verified safe."
                    )

                normalized_dish_allergens = set(normalize_allergens(dish.allergens))
                if dish.veg_type == VegType.EGG:
                    normalized_dish_allergens.add("egg")

                conflicts = sorted(set(restricted_allergens) & normalized_dish_allergens)
                if conflicts:
                    reasons.append(
                        f"Contains restricted allergen(s): {', '.join(conflicts)}."
                    )

        return EligibilityResult(eligible=len(reasons) == 0, reasons=reasons)

    def check_raw_dish_dict(
        self,
        raw_dish: dict,
        user_profile: UserProfile,
    ) -> EligibilityResult:
        """Conservatively evaluate a raw dish payload when allergen data may be missing/ambiguous."""
        restricted = normalize_allergens(user_profile.allergens)
        raw_allergens = raw_dish.get("allergens")
        if restricted:
            if "allergens" not in raw_dish or raw_allergens is None:
                return EligibilityResult(
                    eligible=False,
                    reasons=["Allergen information is missing; dish cannot be verified safe."],
                )
            if isinstance(raw_allergens, list) and any(
                not isinstance(a, str)
                or not a.strip()
                or a.strip().lower() in AMBIGUOUS_ALLERGEN_MARKERS
                or "unknown" in a.strip().lower()
                or "may contain" in a.strip().lower()
                for a in raw_allergens
            ):
                return EligibilityResult(
                    eligible=False,
                    reasons=["Allergen information is ambiguous; dish cannot be verified safe."],
                )
        dish = DishDocument.model_validate(raw_dish)
        return self.check_dish(dish, user_profile)

    def filter_eligible_dishes(
        self,
        dishes: Sequence[DishDocument],
        user_profile: UserProfile,
        *,
        requested_diet: Optional[DietType] = None,
        requested_food_mode: Optional[FoodMode] = None,
    ) -> List[DishDocument]:
        """Return only dishes passing strict diet/mode and allergen eligibility."""
        return [
            d
            for d in dishes
            if self.check_dish(
                d,
                user_profile,
                requested_diet=requested_diet,
                requested_food_mode=requested_food_mode,
            ).eligible
        ]
