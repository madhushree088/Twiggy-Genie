from types import SimpleNamespace

import pytest

from src.commerce import _allowed


@pytest.mark.parametrize("diet, expected", [
    ("veg", False),
    ("jain", False),
    ("eggetarian", True),
    ("nonveg", True),
])
def test_egg_dish_is_allowed_by_existing_diet_policy(diet, expected):
    profile = SimpleNamespace(diet=diet, allergens=[])
    egg_dish = SimpleNamespace(veg_type="egg", jain_friendly=False, allergens=[])
    assert _allowed(profile, egg_dish) is expected


def test_egg_dish_still_obeys_allergen_restrictions_for_eggetarian():
    profile = SimpleNamespace(diet="eggetarian", allergens=["egg"])
    egg_dish = SimpleNamespace(veg_type="egg", jain_friendly=False, allergens=["egg"])
    assert _allowed(profile, egg_dish) is False
