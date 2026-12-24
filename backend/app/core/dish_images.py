"""Canonical dish name normalization and local food-photography asset mapping."""

import re

_VARIANT_SUFFIX_RE = re.compile(r"\s*\((?:Combo|Large|Regular|Special)\)$", re.IGNORECASE)


def base_dish_name(dish_name: str) -> str:
    """Strip variant suffixes such as `(Combo)` or `(Large)` to group food items cleanly."""
    return _VARIANT_SUFFIX_RE.sub("", dish_name).strip()


def canonical_dish_image_key(dish_name: str, cuisine: str = "") -> str:
    """Deterministically map any dataset dish or category to an editorial food photography asset key."""
    n = dish_name.lower()
    c = cuisine.lower()

    if "biryani" in n:
        return "biryani_veg_paneer" if ("paneer" in n or "veg" in n) else "biryani_meat"
    if "dosa" in n:
        return "masala_dosa"
    if any(k in n for k in ("idli", "vada sambar", "medu vada", "rava upma", "lemon rice")):
        return "idli_vada_sambar"
    if "chettinad" in n:
        return "chettinad_chicken"
    if "butter chicken" in n or "rogan josh" in n:
        return "butter_chicken_rogan"
    if "paneer butter masala" in n or "kadai paneer" in n:
        return "paneer_butter_masala"
    if "dal makhani" in n or "jeera rice" in n:
        return "dal_makhani_rice"
    if "chole bhature" in n or "aloo paratha" in n:
        return "chole_bhature_paratha"
    if "hakka noodles" in n or "noodles" in n:
        return "hakka_noodles"
    if "fried rice" in n:
        return "fried_rice"
    if "chilli paneer" in n or "manchurian" in n or "kung pao" in n:
        return "chilli_paneer_manchurian"
    if any(k in n for k in ("pani puri", "bhel puri", "sprouts chaat")):
        return "street_chaat_puri"
    if any(k in n for k in ("pav bhaji", "vada pav", "dabeli")):
        return "pav_bhaji_vada_pav"
    if "kathi roll" in n:
        return "kathi_roll"
    if any(k in n for k in ("prawn", "fish", "crab")):
        return "seafood_prawn_fish"
    if "coastal" in n or "thali" in n:
        return "coastal_thali"
    if any(k in n for k in ("grilled chicken bowl", "millet", "salad", "quinoa", "khichdi")):
        return "healthy_salad_bowl"
    if any(k in n for k in ("gulab jamun", "rasmalai")):
        return "gulab_jamun_rasmalai"
    if any(k in n for k in ("brownie", "custard", "chikki")):
        return "chocolate_brownie_custard"

    if "biryani" in c:
        return "biryani_veg_paneer"
    if "south" in c:
        return "masala_dosa"
    if "north" in c:
        return "paneer_butter_masala"
    if "chinese" in c:
        return "hakka_noodles"
    if "street" in c:
        return "pav_bhaji_vada_pav"
    if "seafood" in c:
        return "seafood_prawn_fish"
    if "healthy" in c:
        return "healthy_salad_bowl"
    if "dessert" in c:
        return "gulab_jamun_rasmalai"
    return "paneer_butter_masala"
