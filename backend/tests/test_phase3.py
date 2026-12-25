import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.db import get_db
from src.main import search_restaurants, restaurant_menu
from src.models import Dish, Restaurant
from src.seed import seed_catalog


class MemorySeedDb:
    def __init__(self):
        self.rows = {Restaurant: {}, Dish: {}}

    def execute(self, statement, parameters=None):
        if parameters is None:
            return 1
        model = Restaurant if statement.table.name == "restaurants" else Dish
        for values in parameters:
            self.rows[model][values["id"]] = SimpleNamespace(**values)

    def flush(self):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass


class MemoryQuery:
    def __init__(self, db, model):
        self.db, self.model, self.expressions = db, model, []

    def filter(self, *expressions):
        self.expressions.extend(expressions)
        return self

    def order_by(self, *_):
        return self

    def all(self):
        rows = self.db.rows.get(self.model, [])
        if isinstance(rows, dict):
            rows = list(rows.values())
        return [row for row in rows if all(self.matches(row, exp) for exp in self.expressions)]

    def first(self):
        rows = self.all()
        return rows[0] if rows else None

    @staticmethod
    def matches(row, exp):
        if exp.__class__.__name__ == "BooleanClauseList":
            return all(MemoryQuery.matches(row, clause) for clause in exp.clauses)
        key = exp.left.key
        actual = getattr(row, key)
        expected = getattr(exp.right, "value", None)
        op = exp.operator.__name__
        if op == "eq": return actual == expected
        if op == "ge": return actual >= expected
        if op == "le": return actual <= expected
        if op == "ilike_op": return actual.casefold() == str(expected).casefold()
        raise AssertionError(f"Unhandled filter operator: {op}")


class MemoryApiDb:
    def __init__(self, restaurants, dishes):
        self.restaurants = restaurants
        self.dishes = dishes
        self.rows = {Restaurant: restaurants, Dish: dishes}

    def query(self, model):
        if model is Dish.id:
            query = MemoryQuery(self, Dish)
            query.all = lambda: [d.id for d in self.dishes if all(query.matches(d, e) for e in query.expressions)]
            return query
        return MemoryQuery(self, model)

    def get(self, model, key):
        return next((row for row in self.restaurants if row.id == key), None)


def rows():
    restaurant = SimpleNamespace(id="R1", name="Green Table", city="Pune", cuisine="Indian",
        description="Fresh meals", lat=1.0, lng=2.0, rating=4.5, open_hours="10:00-22:00",
        is_open=True, price_band=2)
    veg = SimpleNamespace(id="D1", restaurant_id="R1", name="Dal", price=120, veg_type="veg",
        jain_friendly=True, spice_level=2, allergens=["dairy"], prep_minutes=15, rating=4.2)
    return [restaurant], [veg]


def test_seed_imports_all_rows_and_is_idempotent():
    source = Path(__file__).parents[1] / "data"
    restaurants = json.loads((source / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((source / "dishes.json").read_text(encoding="utf-8"))
    db = MemorySeedDb()
    assert seed_catalog(db, source) == (120, 3000)
    assert seed_catalog(db, source) == (120, 3000)
    assert len(db.rows[Restaurant]) == len(restaurants) == 120
    assert len(db.rows[Dish]) == len(dishes) == 3000
    assert db.rows[Dish]["D0001"].restaurant_id == "R001"


def test_restaurant_search_filters_and_menu():
    restaurants, dishes = rows()
    db = MemoryApiDb(restaurants, dishes)
    response = search_restaurants(city="pune", cuisine="indian", vegetarian=True,
        min_price=1, max_price=3, min_rating=4, db=db)
    assert len(response) == 1 and response[0].vegetarian_options is True
    assert search_restaurants(city="Mumbai", cuisine=None, vegetarian=None,
        min_price=None, max_price=None, min_rating=None, db=db) == []
    menu = restaurant_menu("R1", db)
    assert menu.dishes[0].model_dump() == {"id": "D1", "name": "Dal", "price": 120.0,
        "veg_type": "veg", "jain_friendly": True, "spice_level": 2, "allergens": ["dairy"], "prep_minutes": 15}
    with pytest.raises(Exception):
        restaurant_menu("missing", db)
    with pytest.raises(Exception):
        search_restaurants(city=None, cuisine=None, vegetarian=None, min_price=4,
            max_price=2, min_rating=None, db=db)


def test_restaurant_menu_preserves_egg_dish_category():
    from src.main import DishResponse

    restaurants, _ = rows()
    egg_dish = SimpleNamespace(id="D-EGG", restaurant_id="R1", name="Egg curry", price=140,
        veg_type="egg", jain_friendly=False, spice_level=2, allergens=["egg"], prep_minutes=20, rating=4.1)
    menu = restaurant_menu("R1", MemoryApiDb(restaurants, [egg_dish]))
    assert menu.dishes[0].veg_type == "egg"
    assert DishResponse.model_validate(menu.dishes[0].model_dump()).veg_type == "egg"
