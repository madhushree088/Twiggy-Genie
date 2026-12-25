from types import SimpleNamespace

from src.preference_memory import apply_chat_preferences, preference_memory


def test_remembers_explicit_food_preferences_without_changing_safety_profile():
    profile = SimpleNamespace(
        diet="jain",
        allergens=["peanut"],
        favorite_cuisines=[],
        favorite_dishes=[],
        spice_preference=None,
        food_preferences=[],
    )

    changed = apply_chat_preferences(
        profile,
        "My favorite cuisine is Thai, my favorite dish is ramen, "
        "and I prefer medium spice and I prefer food with less oil.",
    )

    assert changed
    assert preference_memory(profile) == {
        "favorite_cuisines": ["Thai"],
        "favorite_dishes": ["Ramen"],
        "spice_preference": "medium",
        "food_preferences": ["prefer food with less oil"],
    }
    assert profile.diet == "jain"
    assert profile.allergens == ["peanut"]


def test_extracts_cuisine_food_and_emphasized_dish_without_losing_other_preferences():
    profile = SimpleNamespace(
        diet="veg",
        allergens=["peanut"],
        favorite_cuisines=[],
        favorite_dishes=[],
        spice_preference=None,
        food_preferences=["less oil"],
    )

    apply_chat_preferences(
        profile,
        "I love South Indian food, especially dosa. I prefer mild spice.",
    )

    assert preference_memory(profile) == {
        "favorite_cuisines": ["South Indian"],
        "favorite_dishes": ["Dosa"],
        "spice_preference": "mild",
        "food_preferences": ["less oil"],
    }


def test_chat_corrections_remove_old_favorites_and_replace_spice_level():
    profile = SimpleNamespace(
        diet="veg",
        allergens=["dairy"],
        favorite_cuisines=["Thai"],
        favorite_dishes=["ramen"],
        spice_preference="mild",
        food_preferences=["like ramen"],
    )

    apply_chat_preferences(profile, "I no longer like Thai cuisine. I don't like ramen. I prefer spicy food.")

    assert profile.favorite_cuisines == []
    assert profile.favorite_dishes == []
    assert profile.spice_preference == "spicy"
    assert profile.food_preferences == ["dislikes Thai cuisine", "dislikes ramen"]
    assert profile.diet == "veg"
    assert profile.allergens == ["dairy"]


def test_non_preference_requests_do_not_change_memory():
    profile = SimpleNamespace(
        diet="veg",
        allergens=[],
        favorite_cuisines=[],
        favorite_dishes=[],
        spice_preference=None,
        food_preferences=[],
    )

    assert not apply_chat_preferences(profile, "Find spicy food and order a dessert.")
    assert preference_memory(profile) == {
        "favorite_cuisines": [],
        "favorite_dishes": [],
        "spice_preference": None,
        "food_preferences": [],
    }
