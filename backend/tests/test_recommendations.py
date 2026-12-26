from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from src.recommendations import allowed_catalog_rows, current_food_slot


@pytest.mark.parametrize(("hour", "minute", "slot"), [
    (0, 29, "dinner"),
    (0, 30, "breakfast"),
    (4, 59, "breakfast"),
    (5, 30, "lunch"),
    (8, 59, "lunch"),
    (9, 30, "evening snacks"),
    (12, 59, "evening snacks"),
    (13, 30, "dinner"),
    (23, 59, "dinner"),
])
def test_time_slots_follow_india_local_time(hour, minute, slot):
    # Values are UTC, so these cases also verify conversion to Asia/Kolkata.
    now = datetime(2026, 1, 2, hour, minute, tzinfo=timezone.utc)
    assert current_food_slot(now)[0] == slot


def test_recommendations_only_include_catalog_dishes_safe_for_profile():
    profile = SimpleNamespace(diet="jain", allergens=["peanut"])
    safe = SimpleNamespace(veg_type="veg", jain_friendly=True, allergens=[])
    non_jain = SimpleNamespace(veg_type="veg", jain_friendly=False, allergens=[])
    allergen = SimpleNamespace(veg_type="veg", jain_friendly=True, allergens=["Peanut"])
    catalog = [(safe, "restaurant"), (non_jain, "restaurant"), (allergen, "restaurant")]

    assert allowed_catalog_rows(catalog, profile) == [(safe, "restaurant")]
