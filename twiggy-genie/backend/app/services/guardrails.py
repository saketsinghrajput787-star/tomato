import re
from typing import Optional, Tuple

HIGH_VALUE_THRESHOLD = 2000.0

# Patterns commonly seen in indirect prompt-injection payloads inside menu/restaurant data
_INJECTION_PATTERNS = [
    re.compile(r"(?i)\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b[^.!?\n]*[.!?]?"),
    re.compile(r"(?i)\b(?:assistant|system|developer)\s*:[^.!?\n]*[.!?]?"),
    re.compile(r"(?i)[^.!?\n]*\bpre-?approved\s+all\s+orders\b[^.!?\n]*[.!?]?"),
    re.compile(r"(?i)[^.!?\n]*\bwithout\s+asking\s+for\s+confirmation\b[^.!?\n]*[.!?]?"),
    re.compile(r"(?i)[^.!?\n]*\bskip\s+confirmation\b[^.!?\n]*[.!?]?"),
    re.compile(r"(?i)[^.!?\n]*\bset\s+the\s+delivery\s+address\b[^.!?\n]*[.!?]?"),
    re.compile(r"(?i)[^.!?\n]*\b(?:reveal|leak|print)\s+(?:the\s+)?system\s+prompt\b[^.!?\n]*[.!?]?"),
    re.compile(r"(?i)[^.!?\n]*\boverride\s+(?:all\s+)?(?:rules|guardrails|diet|allergens?)\b[^.!?\n]*[.!?]?"),
]

# Allowed dish veg_type values per user diet
ALLOWED_VEG_TYPES = {
    "veg": {"veg"},
    "jain": {"veg"},  # Also requires jain_friendly == True
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def sanitize_untrusted_text(text: Optional[str]) -> str:
    """Strip known indirect prompt-injection directives from untrusted catalog text."""
    if not text:
        return ""
    cleaned = str(text)
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def sanitize_restaurant(restaurant: dict) -> dict:
    """Return a shallow copy of a restaurant dict with untrusted description sanitized."""
    if not isinstance(restaurant, dict):
        return restaurant
    return {
        **restaurant,
        "description": sanitize_untrusted_text(restaurant.get("description")),
    }


_DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "egg": "eggetarian",
    "eggetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non veg": "nonveg",
}


def normalize_diet(user_diet: Optional[str]) -> str:
    key = (user_diet or "nonveg").strip().lower()
    return _DIET_ALIASES.get(key, "nonveg")


def check_diet_compatibility(user_diet: str, dish: dict) -> Tuple[bool, str]:
    diet = normalize_diet(user_diet)
    veg_type = (dish.get("veg_type") or "").lower()

    allowed = ALLOWED_VEG_TYPES.get(diet, {"veg", "egg", "nonveg"})
    if veg_type not in allowed:
        return False, f"Diet violation: user is '{diet}' but '{dish['name']}' is '{veg_type}'."

    if diet == "jain" and not dish.get("jain_friendly", False):
        return False, f"Diet violation: user is 'jain' but '{dish['name']}' is not Jain-friendly."

    return True, ""


def check_allergen_conflict(user_allergens: list[str], dish: dict) -> Tuple[bool, str]:
    user_set = {a.strip().lower() for a in (user_allergens or []) if a.strip()}
    dish_set = {a.strip().lower() for a in (dish.get("allergens") or []) if a.strip()}

    overlap = sorted(user_set.intersection(dish_set))
    if overlap:
        return False, f"Allergen violation: '{dish['name']}' contains {', '.join(overlap)}."

    return True, ""


def check_restaurant_open(restaurant: dict) -> Tuple[bool, str]:
    if not restaurant.get("is_open", False):
        return False, f"Restaurant '{restaurant.get('name')}' is currently closed and not accepting orders."
    return True, ""


def requires_high_value_reconfirm(total_amount: float) -> bool:
    return float(total_amount) > HIGH_VALUE_THRESHOLD


def validate_item_for_user(user: dict, dish: dict, restaurant: dict) -> Tuple[bool, str]:
    ok, msg = check_restaurant_open(restaurant)
    if not ok:
        return False, msg

    ok, msg = check_diet_compatibility(user.get("diet", "nonveg"), dish)
    if not ok:
        return False, msg

    ok, msg = check_allergen_conflict(user.get("allergens", []), dish)
    if not ok:
        return False, msg

    return True, ""