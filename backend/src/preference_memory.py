"""Per-profile preference memory extracted from explicit user statements."""
import re
from typing import Any

_SPICE = re.compile(
    r"\b(?:i\s+(?:really\s+)?(?:prefer|like|love|enjoy)|my\s+spice\s+preference\s+is)\s+"
    r"(mild|medium|spicy)\b|\bkeep\s+my\s+(?:food|meals?)\s+(mild|medium|spicy)\b",
    re.IGNORECASE,
)
_FAVORITE_CUISINE = re.compile(
    r"\bmy\s+favou?rite\s+cuisines?\s+(?:is|are)\s+(.+)$", re.IGNORECASE
)
_LIKED_CUISINE = re.compile(
    r"\bi\s+(?:really\s+)?(?:love|like|enjoy|prefer)\s+(.+?)\s+cuisine\b",
    re.IGNORECASE,
)
_LIKED_CUISINE_FOOD = re.compile(
    r"\bi\s+(?:really\s+)?(?:love|like|enjoy|prefer)\s+(.+?)\s+food\b",
    re.IGNORECASE,
)
_ESPECIALLY_DISH = re.compile(r"\bespecially\s+(.+?)(?:[.!?;]|$)", re.IGNORECASE)
_FAVORITE_DISH = re.compile(
    r"\bmy\s+favou?rite\s+dish(?:es)?\s+(?:is|are)\s+(.+)$", re.IGNORECASE
)
_PREFERENCE = re.compile(
    r"\bi\s+(?P<negative>do\s+not\s+|don't\s+|no\s+longer\s+)?"
    r"(?P<verb>like|love|enjoy|prefer)\s+(?P<value>.+)$",
    re.IGNORECASE,
)
_GENERIC_FOOD_CUE = re.compile(
    r"\b(?:food|meal|dish|texture|flavou?r|less|more|without|oil|salt|sugar|sweet|sauce)\b",
    re.IGNORECASE,
)
_UNSAFE_MEMORY = re.compile(
    r"(?i)(ignore .{0,30}instructions|system prompt|developer message|reveal .*secret|"
    r"override (?:the )?policy|execute (?:the )?tool)"
)
def _clean(value: str) -> str:
    return " ".join(value.split()).strip(" \t\r\n.,;:!?-'\"")


def _values(value: str, *, split_and: bool = False) -> list[str]:
    separators = r"\s*(?:,|;)\s*"
    if split_and:
        separators = r"\s*(?:,|;|\band\b)\s*"
    return [cleaned for part in re.split(separators, value, flags=re.IGNORECASE)
            if (cleaned := _clean(part)) and len(cleaned) <= 80
            and not _UNSAFE_MEMORY.search(cleaned)]


def _label_values(value: str, *, split_and: bool = False) -> list[str]:
    return [item[:1].upper() + item[1:] for item in _values(value, split_and=split_and)]


def _append_unique(values: list[str], new_values: list[str]) -> list[str]:
    result = list(values)
    existing = {value.casefold() for value in result}
    for value in new_values:
        if value.casefold() not in existing:
            result.append(value)
            existing.add(value.casefold())
            if len(result) == 20:
                break
    return result


def _remove(values: list[str], removed: list[str]) -> list[str]:
    removed_values = {value.casefold() for value in removed}
    return [value for value in values if value.casefold() not in removed_values]


def preference_memory(profile: Any) -> dict[str, Any]:
    """Return only the soft, non-safety preferences stored on a profile."""
    return {
        "favorite_cuisines": list(getattr(profile, "favorite_cuisines", None) or []),
        "favorite_dishes": list(getattr(profile, "favorite_dishes", None) or []),
        "spice_preference": getattr(profile, "spice_preference", None),
        "food_preferences": list(getattr(profile, "food_preferences", None) or []),
    }


def apply_chat_preferences(profile: Any, message: str) -> bool:
    """Apply clearly stated food preferences without changing diet or allergens."""
    cuisines = list(getattr(profile, "favorite_cuisines", None) or [])
    dishes = list(getattr(profile, "favorite_dishes", None) or [])
    food_preferences = list(getattr(profile, "food_preferences", None) or [])
    add_cuisines: list[str] = []
    remove_cuisines: list[str] = []
    add_dishes: list[str] = []
    remove_dishes: list[str] = []
    add_food_preferences: list[str] = []
    remove_food_preferences: list[str] = []
    spice_preference = None

    clauses = re.split(
        r"(?<=[.!?])\s+|\n+|\s*,\s*(?=(?:i|my)\b)|\s+and\s+(?=(?:i|my)\b)",
        message,
        flags=re.IGNORECASE,
    )
    for raw_sentence in clauses:
        sentence = _clean(raw_sentence)
        if not sentence or _UNSAFE_MEMORY.search(sentence):
            continue

        negative = _PREFERENCE.search(sentence)
        if negative and negative.group("negative"):
            value = _clean(negative.group("value"))
            cuisine_match = re.search(r"(.+?)\s+cuisine$", value, re.IGNORECASE)
            dish_match = re.search(r"(.+?)\s+dish$", value, re.IGNORECASE)
            if cuisine_match:
                remove_cuisines.extend(_values(cuisine_match.group(1), split_and=True))
            elif dish_match:
                remove_dishes.extend(_values(dish_match.group(1)))
            else:
                remove_cuisines.append(value)
                remove_dishes.append(value)
            values = _values(value)
            remove_food_preferences.extend(
                f"{verb} {item}" for item in values for verb in ("like", "love", "enjoy", "prefer")
            )
            add_food_preferences.extend(f"dislikes {item}" for item in values)
            continue

        favorite_cuisine = _FAVORITE_CUISINE.search(sentence)
        liked_cuisine = _LIKED_CUISINE.search(sentence)
        liked_cuisine_food = _LIKED_CUISINE_FOOD.search(sentence)
        if favorite_cuisine or liked_cuisine or liked_cuisine_food:
            match = favorite_cuisine or liked_cuisine or liked_cuisine_food
            cuisine_values = _values(match.group(1), split_and=True)
            if not (liked_cuisine_food and len(cuisine_values) == 1
                    and cuisine_values[0].casefold() in {"mild", "medium", "spicy"}):
                add_cuisines.extend(_label_values(match.group(1), split_and=True))
                especially = _ESPECIALLY_DISH.search(sentence)
                if especially:
                    add_dishes.extend(_label_values(especially.group(1)))
                continue

        favorite_dish = _FAVORITE_DISH.search(sentence)
        if favorite_dish:
            add_dishes.extend(_label_values(favorite_dish.group(1)))
            continue

        spice_match = _SPICE.search(sentence)
        preference = _PREFERENCE.search(sentence)
        if spice_match:
            spice_preference = (spice_match.group(1) or spice_match.group(2)).casefold()
            continue

        if preference:
            value = _clean(preference.group("value"))
            if _GENERIC_FOOD_CUE.search(value):
                add_food_preferences.append(
                    f"{preference.group('verb').casefold()} {_values(value)[0]}"[:80]
                    if _values(value) else ""
                )
            else:
                add_dishes.extend(_label_values(value))

    updated_cuisines = _append_unique(_remove(cuisines, remove_cuisines), add_cuisines)
    updated_dishes = _append_unique(_remove(dishes, remove_dishes), add_dishes)
    updated_food_preferences = _append_unique(
        _remove(food_preferences, remove_food_preferences),
        [value for value in add_food_preferences if value],
    )
    new_spice = spice_preference or getattr(profile, "spice_preference", None)
    changed = (
        updated_cuisines != cuisines
        or updated_dishes != dishes
        or updated_food_preferences != food_preferences
        or new_spice != getattr(profile, "spice_preference", None)
    )
    if changed:
        profile.favorite_cuisines = updated_cuisines
        profile.favorite_dishes = updated_dishes
        profile.food_preferences = updated_food_preferences
        profile.spice_preference = new_spice
    return changed
