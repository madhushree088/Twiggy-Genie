"""Shared catalog field types used by the HTTP and MCP APIs."""
from typing import Literal, TypeAlias


# ``egg`` is a source dataset category. ``eggetarian`` remains accepted for
# compatibility with existing catalog/API data; neither is normalized to veg.
DishVegType: TypeAlias = Literal["veg", "egg", "eggetarian", "nonveg"]
