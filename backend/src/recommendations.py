"""Time slots and safe, catalog-backed food recommendations."""
from datetime import datetime, time
from zoneinfo import ZoneInfo

from src.commerce import _allowed

INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")

TIME_SLOTS = (
    (time(6), time(11), "breakfast", "It's breakfast time! Would you like something to start your day?"),
    (time(11), time(15), "lunch", "It's lunchtime! Would you like something for lunch?"),
    (time(15), time(19), "evening snacks", "It's evening! Would you like some snacks?"),
)
DINNER = ("dinner", "It's dinner time! Would you like something for dinner?")


def current_food_slot(now: datetime | None = None) -> tuple[str, str]:
    local_time = (now or datetime.now(INDIA_TIMEZONE)).astimezone(INDIA_TIMEZONE).time()
    for start, end, slot, message in TIME_SLOTS:
        if start <= local_time < end:
            return slot, message
    return DINNER


def allowed_catalog_rows(rows, profile):
    """Keep recommendations tied to catalog rows that pass the order policy."""
    return [(dish, restaurant) for dish, restaurant in rows if _allowed(profile, dish)]
