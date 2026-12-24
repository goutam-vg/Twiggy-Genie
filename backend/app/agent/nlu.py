"""Deterministic NLU constraint extraction and explicit-confirmation classification for Genie."""

from dataclasses import dataclass
import re
from typing import Dict, List, Optional

WORD_NUMBERS: Dict[str, int] = {
    "one": 1,
    "a": 1,
    "an": 1,
    "two": 2,
    "couple": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

CUISINE_KEYWORDS: Dict[str, str] = {
    "south indian": "South Indian",
    "north indian": "North Indian",
    "street food": "Street Food",
    "chaat": "Street Food",
    "snacks": "Street Food",
    "snack": "Street Food",
    "chinese": "Chinese",
    "biryani": "Biryani",
    "seafood": "Seafood",
    "healthy": "Healthy",
    "salad": "Healthy",
    "dessert": "Desserts",
    "desserts": "Desserts",
    "sweet": "Desserts",
    "sweets": "Desserts",
}

CONFIRM_EXACT_PHRASES = {
    "yes",
    "y",
    "yes please",
    "yes place order",
    "yes place the order",
    "place order",
    "place the order",
    "confirm",
    "confirm order",
    "confirm the order",
    "confirm it",
    "go ahead",
    "proceed",
    "looks good confirm",
    "looks good go ahead",
    "approve",
    "approve order",
    "approve high value order",
    "approve high value",
    "yes approve",
    "yes i approve",
    "yes approve order",
    "yes approve high value",
    "yes approve high value order",
    "yes i explicitly approve",
    "yes i approve this order",
}

NON_CONFIRM_TOKENS = (
    "add ",
    "remove",
    "swap",
    "replace",
    "make it",
    "change",
    "instead",
    "cheaper",
    "another restaurant",
    "different restaurant",
    "show another",
    "cancel",
    "wait",
    "stop",
    "don't",
    "do not",
    "not yet",
    "less spicy",
    "more spicy",
    "under ",
    "how much",
    "what is",
    "why ",
    "track",
)

DISH_KEYWORDS = (
    "hyderabadi chicken biryani",
    "mutton biryani",
    "egg biryani",
    "veg dum biryani",
    "prawn curry",
    "chicken biryani",
    "egg fried rice",
    "schezwan fried rice",
    "fried rice",
    "paneer biryani",
    "paneer butter masala",
    "masala dosa",
    "mysore masala dosa",
    "rava upma",
    "lemon rice",
    "medu vada",
    "idli sambar",
    "gulab jamun",
    "rasmalai",
    "chocolate brownie",
    "fruit custard",
    "peanut chikki",
    "kadai paneer",
    "chilli paneer",
    "veg manchurian",
    "veg hakka noodles",
    "butter chicken",
    "rogan josh",
    "dal makhani",
    "chole bhature",
    "aloo paratha",
    "jeera rice",
    "chettinad chicken",
    "grilled chicken bowl",
    "quinoa salad",
    "paneer tikka salad",
    "millet khichdi",
    "sprouts chaat",
    "chicken kathi roll",
    "pani puri",
    "bhel puri",
    "pav bhaji",
    "vada pav",
    "dabeli",
    "fish fry",
    "crab masala",
    "paneer",
    "biryani",
    "dosa",
    "idli",
    "vada",
    "upma",
    "curry",
    "prawn",
    "shrimp",
    "chicken",
    "mutton",
    "fish",
    "egg",
    "rice",
    "noodles",
    "manchurian",
    "naan",
    "roti",
    "thali",
    "dessert",
    "sweet",
    "brownie",
    "jamun",
    "halwa",
    "kheer",
    "salad",
    "soup",
    "pizza",
    "pasta",
)

HIGH_VALUE_TOKENS = (
    "approve",
    "high value",
    "high-value",
    "above 2000",
    "over 2000",
    "2000",
    "extra approval",
)


@dataclass
class ConfirmationIntent:
    """Deterministic classification of whether an HTTP user message approves checkout."""

    is_explicit_confirm: bool = False
    is_explicit_high_value_approval: bool = False
    is_rejection_or_abort: bool = False


@dataclass
class ExtractedConstraints:
    """Structured constraints & conversational intent extracted from user text."""

    intent_kind: str = "order_request"
    city: Optional[str] = None
    cuisine: Optional[str] = None
    dish_query: Optional[str] = None
    restaurant_query: Optional[str] = None
    max_total: Optional[int] = None
    max_eta_minutes: Optional[int] = None
    min_spice: Optional[int] = None
    max_spice: Optional[int] = None
    quantity: int = 1
    dish_id: Optional[str] = None
    restaurant_id: Optional[str] = None
    order_id: Optional[str] = None
    clarification_question: Optional[str] = None
    requested_terms: Optional[List[str]] = None


def extract_explicit_food_mode_request(message: str) -> Optional[str]:
    """Detect explicit customer requests to change/browse a specific food mode (`all`, `veg`, `nonveg`, `egg`, `jain`).

    Carefully ignores self-identification statements like `"I am vegetarian, but today I want chicken biryani"`
    so those trigger a polite confirmation question instead of silently switching modes.
    """
    lower = message.lower().strip()
    if not lower:
        return None

    # Contrast statements ("I am vegetarian, but today I want ...") are conflicts, not explicit switches
    if any(marker in lower for marker in ("but today", "instead i want", "i am veg", "i'm veg", "i am vegetarian", "i'm vegetarian")) and "switch to" not in lower:
        return None

    # Explicit "switch / change / set / show all / show non-veg / show veg"
    if re.search(r"\b(?:switch|change|set|show|browse|want|find)\b.*\b(?:non[-\s]?veg|nonveg|non[-\s]?vegetarian)\b|\b(?:non[-\s]?veg|nonveg)\b", lower):
        if "no non" not in lower and "not non" not in lower:
            return "nonveg"
    if re.search(r"\b(?:switch|change|set)\s+(?:food\s+mode\s+)?(?:to\s+)?all\b|\ball\s+food\b", lower):
        return "all"
    if re.search(r"\b(?:switch|change|set)\s+(?:food\s+mode\s+)?(?:to\s+)?jain\b", lower):
        return "jain"
    if re.search(r"\b(?:switch|change|set)\s+(?:food\s+mode\s+)?(?:to\s+)?egg(?:etarian)?\b", lower):
        return "egg"
    if re.search(r"\b(?:switch|change|set)\s+(?:food\s+mode\s+)?(?:to\s+)?(?:veg|vegetarian)\b|\b(?:veg\s+only|vegetarian\s+mode)\b", lower):
        return "veg"
    return None


def classify_mode_switch_reply(message: str) -> Optional[bool]:
    """Classify affirmative (True), negative (False), or unrelated (None) reply to a food-mode switch prompt."""
    norm = _normalize_text(message)
    if not norm:
        return None
    if any(
        norm == p or norm.startswith(p + " ")
        for p in ("no", "nope", "cancel", "keep ", "stay ", "nevermind", "don't", "do not")
    ):
        return False
    if any(
        tok in norm
        for tok in ("yes", "yep", "sure", "ok", "okay", "switch", "go ahead", "please do", "confirm", "activate", "non veg", "nonveg", "all")
    ) and not any(tok in norm for tok in ("no ", "not ", "don't", "do not")):
        return True
    return None


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[₹,!?.]+", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def classify_confirmation_intent(
    message: str,
    *,
    has_pending_confirmation: bool,
    requires_high_value_approval: bool,
    high_value_prompt_count: int,
) -> ConfirmationIntent:
    """Deterministically classify explicit user checkout/high-value approvals from HTTP text."""
    if not has_pending_confirmation:
        return ConfirmationIntent()

    norm = _normalize_text(message)
    if not norm:
        return ConfirmationIntent()

    if (
        not re.search(r"\bmy\s+order\b|\bord_", norm)
        and any(norm == tok or norm.startswith(tok + " ") for tok in ("no", "nope", "cancel", "stop", "don't", "do not", "wait", "nevermind"))
    ):
        return ConfirmationIntent(is_rejection_or_abort=True)

    if any(bad in norm for bad in NON_CONFIRM_TOKENS):
        return ConfirmationIntent()

    explicit_hv_words = any(tok in norm for tok in HIGH_VALUE_TOKENS)
    is_confirm = norm in CONFIRM_EXACT_PHRASES or (
        explicit_hv_words and any(ok in norm for ok in ("yes", "approve", "confirm", "proceed", "ahead"))
    )
    if not is_confirm:
        # Allow polite short combinations such as "yes go ahead place it"
        if re.fullmatch(
            r"(yes|ok|okay|sure|yep)(\s+(please|go ahead|place( the)? order|confirm( it)?|proceed))*",
            norm,
        ):
            is_confirm = True

    if not is_confirm:
        return ConfirmationIntent()

    is_hv_approved = False
    if requires_high_value_approval:
        # Require explicit high-value acknowledgement OR a second explicit HTTP confirmation
        # after the user already received the >₹2,000 additional approval prompt.
        is_hv_approved = explicit_hv_words or high_value_prompt_count >= 1

    return ConfirmationIntent(
        is_explicit_confirm=True,
        is_explicit_high_value_approval=is_hv_approved,
    )


def _extract_quantity(lower: str) -> int:
    m_for = re.search(r"\bfor\s+(two|three|four|five|\d+)\b", lower)
    if m_for:
        raw = m_for.group(1)
        if raw in WORD_NUMBERS:
            return WORD_NUMBERS[raw]
        return max(1, min(50, int(raw)))

    m_make = re.search(r"\bmake\s+it\s+(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b", lower)
    if m_make:
        raw = m_make.group(1)
        if raw in WORD_NUMBERS:
            return WORD_NUMBERS[raw]
        return max(1, min(50, int(raw)))

    m_count = re.search(
        r"\b(?:order|get|want|add|send)?\s*(\d{1,2})\s+(?!minutes?\b|mins?\b|rupees?\b|rs\b|inr\b)[a-z]+",
        lower,
    )
    if m_count:
        val = int(m_count.group(1))
        if 1 <= val <= 50:
            return val
    return 1


def extract_order_constraints(message: str) -> ExtractedConstraints:
    """Extract structured food-ordering constraints, quantities, and conversational intents."""
    raw = message.strip()
    lower = raw.lower()
    norm = _normalize_text(raw)

    # Canonical dataset IDs if explicitly referenced (e.g. UI -> Genie actions)
    m_ord = re.search(r"\b(ord_[a-zA-Z0-9]+)\b", raw)
    order_id = m_ord.group(1) if m_ord else None
    m_dish_id = re.search(r"\b(D\d{4})\b", raw)
    dish_id = m_dish_id.group(1) if m_dish_id else None
    m_rest_id = re.search(r"\b(R\d{3})\b", raw)
    restaurant_id = m_rest_id.group(1) if m_rest_id else None

    # Tracking / cancellation / view cart / usual order
    if re.search(r"\b(track|where is|status of)\b.*\border\b|\border status\b", lower):
        return ExtractedConstraints(intent_kind="track_order", order_id=order_id)
    if re.search(r"\bcancel\b.*\border\b|^cancel$", lower):
        return ExtractedConstraints(intent_kind="cancel_order", order_id=order_id)
    if re.search(r"\b(view|show|check|what'?s in)\b.*\bcart\b", lower):
        return ExtractedConstraints(intent_kind="view_cart")
    if "usual" in lower:
        m_rest = re.search(r"\bfrom\s+([A-Za-z0-9 '&._-]{2,60})", raw, flags=re.IGNORECASE)
        rest_name = m_rest.group(1).strip(" .?,!") if m_rest else None
        if any(w in lower for w in ("order my usual", "get my usual", "reorder", "repeat")):
            return ExtractedConstraints(intent_kind="order_usual", restaurant_query=rest_name)
        return ExtractedConstraints(intent_kind="usual_query", restaurant_query=rest_name)

    # Multi-turn cart / exploration intents
    if dish_id and re.search(r"\b(set|change|update)\b.*\bquantity\b", lower):
        m_qty = re.search(r"\b(?:to|quantity)\s*(\d{1,2})\b", lower)
        q_val = max(1, min(50, int(m_qty.group(1)))) if m_qty else _extract_quantity(lower)
        return ExtractedConstraints(intent_kind="set_item_qty", dish_id=dish_id, quantity=q_val)
    if dish_id and re.search(r"\bremove\b", lower):
        return ExtractedConstraints(intent_kind="remove_item", dish_id=dish_id)
    if re.search(r"\b(remove\s+(that|it|this|last)|clear\s+(my\s+)?cart)\b", lower):
        return ExtractedConstraints(intent_kind="remove_item")
    if re.search(r"\bmake\s+it\s+(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b", lower):
        return ExtractedConstraints(intent_kind="make_it_qty", quantity=_extract_quantity(lower))
    if re.search(r"\b(show|try|pick|find)\s+(another|different|other)\s+restaurant\b|\banother restaurant\b", lower):
        return ExtractedConstraints(intent_kind="another_restaurant")
    if re.search(r"\b(something\s+cheaper|cheaper\s+option|less\s+expensive|lower\s+price)\b", lower):
        return ExtractedConstraints(intent_kind="cheaper")
    if re.search(r"\bswap\b|\breplace\b|\bless\s+spicy\b|\bmilder\b|\bnot\s+too\s+spicy\b", lower):
        max_sp = 2 if any(k in lower for k in ("less spicy", "milder", "mild", "not too spicy")) else None
        return ExtractedConstraints(intent_kind="swap_item", max_spice=max_sp)

    # Budget / max total
    max_total: Optional[int] = None
    m_budget = re.search(
        r"\b(?:under|below|within|less than|max(?:imum)?|budget(?:\s+of)?)\s*(?:₹|rs\.?|inr)?\s*(\d+)\b",
        lower,
    )
    if m_budget:
        max_total = int(m_budget.group(1))

    # Max delivery ETA
    max_eta: Optional[int] = None
    m_eta = re.search(
        r"\b(?:arrives?\s+in|within|under|in)\s+(\d+)\s*(?:minutes?|mins?)\b",
        lower,
    )
    if m_eta:
        max_eta = int(m_eta.group(1))

    # Spice level preferences
    min_spice: Optional[int] = None
    max_spice: Optional[int] = None
    if "no spice" in lower or "spice level 0" in lower or "zero spice" in lower:
        max_spice = 0
    elif "very spicy" in lower or "extra spicy" in lower:
        min_spice = 4
    elif "spicy" in lower and "not spicy" not in lower and "less spicy" not in lower:
        min_spice = 3
    elif "mild" in lower or "less spicy" in lower or "not spicy" in lower:
        max_spice = 2

    # Explicit city mention (only recognized cities)
    city: Optional[str] = None
    for cand in ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"):
        if re.search(rf"\b{cand.lower()}\b", lower):
            city = cand
            break

    # Restaurant name ("from <name>")
    restaurant_query: Optional[str] = None
    m_from = re.search(
        r"\bfrom\s+([A-Za-z0-9 '&._-]+?)(?:,|\s+whatever\b|\s+please\b|$)",
        raw,
        flags=re.IGNORECASE,
    )
    if m_from:
        cand_rest = m_from.group(1).strip(" .?,!")
        if cand_rest.lower() not in {"here", "there", "that restaurant"}:
            restaurant_query = cand_rest

    # Cuisine matching
    cuisine: Optional[str] = None
    for kw, canonical in CUISINE_KEYWORDS.items():
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            cuisine = canonical
            break

    # Dish keyword matching
    dish_query: Optional[str] = None
    matched_terms: List[str] = []
    for kw in DISH_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            matched_terms.append(kw)
            if dish_query is None and kw not in {"dessert", "sweet"}:
                dish_query = kw

    quantity = _extract_quantity(lower)

    # Ambiguous / underspecified requests requiring one clarifying question
    vague_phrases = {
        "something nice",
        "anything nice",
        "order something nice",
        "something good",
        "anything",
        "surprise me",
        "order food",
        "order something",
        "i am hungry",
        "im hungry",
        "hungry",
        "food",
    }
    if (
        norm in vague_phrases
        and cuisine is None
        and dish_query is None
        and restaurant_query is None
        and max_total is None
        and max_eta is None
        and min_spice is None
        and max_spice is None
    ):
        return ExtractedConstraints(
            intent_kind="clarify_vague",
            clarification_question=(
                "I'd love to help! What cuisine or dish are you craving today "
                "(for example, South Indian, North Indian, Biryani, Chinese, or Desserts), "
                "and do you have a price or spice preference?"
            ),
        )

    return ExtractedConstraints(
        intent_kind="order_request",
        city=city,
        cuisine=cuisine,
        dish_query=dish_query,
        restaurant_query=restaurant_query,
        max_total=max_total,
        max_eta_minutes=max_eta,
        min_spice=min_spice,
        max_spice=max_spice,
        quantity=quantity,
        dish_id=dish_id,
        restaurant_id=restaurant_id,
        requested_terms=matched_terms,
    )
