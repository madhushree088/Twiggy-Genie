"""Idempotently load the bundled restaurant and dish catalogue."""
import json
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.db import SessionLocal
from src.models import Dish, Restaurant

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def load_json(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        records = json.load(source)
    if not isinstance(records, list):
        raise ValueError(f"{path.name} must contain a JSON list")
    return records


def seed_catalog(db: Session, data_dir: Path = DATA_DIR) -> tuple[int, int]:
    # Fail fast before reading or writing catalogue records when PostgreSQL is unavailable.
    db.execute(text("SELECT 1"))
    restaurants = load_json(data_dir / "restaurants.json")
    dishes = load_json(data_dir / "dishes.json")
    restaurant_ids = {row["id"] for row in restaurants}
    if any(row["restaurant_id"] not in restaurant_ids for row in dishes):
        raise ValueError("Dish references a restaurant missing from the dataset")
    try:
        restaurant_stmt = insert(Restaurant)
        db.execute(restaurant_stmt.on_conflict_do_update(
            index_elements=[Restaurant.id],
            set_={key: getattr(restaurant_stmt.excluded, key) for key in restaurants[0] if key != "id"},
        ), restaurants)
        dish_stmt = insert(Dish)
        db.execute(dish_stmt.on_conflict_do_update(
            index_elements=[Dish.id],
            set_={key: getattr(dish_stmt.excluded, key) for key in dishes[0] if key != "id"},
        ), dishes)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return len(restaurants), len(dishes)


def main() -> None:
    with SessionLocal() as db:
        restaurant_count, dish_count = seed_catalog(db)
    print(f"Seeded {restaurant_count} restaurants and {dish_count} dishes.")


if __name__ == "__main__":
    main()
