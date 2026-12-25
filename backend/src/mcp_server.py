"""Official MCP SDK server exposing the authenticated Twiggy commerce tools."""
import uuid
from contextlib import contextmanager
from typing import Annotated, Iterator

from fastapi import HTTPException
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.auth import authenticate_token
from src.commerce import (
    CartItemInput, CartResponse, OrderResponse, PlaceOrderInput, PreviewResponse,
    QuantityInput, TrackResponse,
    add_to_cart as api_add_to_cart,
    cancel_order as api_cancel_order,
    place_order as api_place_order,
    replace_cart_item as api_replace_cart_item,
    preview_order as api_preview_order,
    track_order as api_track_order,
    view_cart as api_view_cart,
)
from src.db import SessionLocal
from src.models import User
from src.schemas import DishVegType

mcp_server = MCPServer(
    "Twiggy Genie",
    instructions="Use the authenticated tools to search restaurants, manage the caller's cart, and preview and manage orders.",
)


class MCPToolError(RuntimeError):
    """An expected tool failure to return to the MCP client as a tool error."""


class RestaurantToolOutput(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    vegetarian_options: bool


class DishToolOutput(BaseModel):
    id: str
    name: str
    price: float
    veg_type: DishVegType
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int


class MenuToolOutput(BaseModel):
    restaurant_id: str
    restaurant_name: str
    dishes: list[DishToolOutput]


@contextmanager
def _authenticated_session(ctx: Context) -> Iterator[tuple[Session, User]]:
    headers = ctx.headers or {}
    authorization = headers.get("authorization", "")
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.casefold() != "bearer" or not token.strip():
        raise MCPToolError("A valid Bearer token is required")
    db = SessionLocal()
    try:
        try:
            user = authenticate_token(token.strip(), db)
        except HTTPException:
            raise MCPToolError("Invalid bearer token") from None
        yield db, user
    finally:
        db.close()


def _run(ctx: Context, operation):
    with _authenticated_session(ctx) as (db, user):
        try:
            return operation(db, user)
        except HTTPException as error:
            raise MCPToolError(str(error.detail)) from None


@mcp_server.tool(structured_output=True)
def search_restaurants(
    ctx: Context,
    city: str | None = None,
    cuisine: str | None = None,
    vegetarian: bool | None = None,
    min_price: Annotated[int | None, Field(ge=1, le=5, description="Restaurant price band from 1 (lowest) to 5 (highest), not a rupee amount")] = None,
    max_price: Annotated[int | None, Field(ge=1, le=5, description="Restaurant price band from 1 (lowest) to 5 (highest), not a rupee amount")] = None,
    min_rating: Annotated[float | None, Field(ge=0, le=5)] = None,
) -> list[RestaurantToolOutput]:
    """Search by city, cuisine, dietary options, rating, and price band. min_price/max_price are integer bands 1-5, never rupee amounts; omit them when the user gives a rupee budget."""
    def operation(db: Session, _user: User) -> list[RestaurantToolOutput]:
        from src.main import search_restaurants as api_search_restaurants

        rows = api_search_restaurants(city=city, cuisine=cuisine, vegetarian=vegetarian,
                                      min_price=min_price, max_price=max_price,
                                      min_rating=min_rating, db=db)
        return [RestaurantToolOutput.model_validate(row.model_dump()) for row in rows]

    return _run(ctx, operation)


@mcp_server.tool(structured_output=True)
def get_menu(
    ctx: Context,
    restaurant_id: Annotated[str, Field(min_length=1)],
) -> MenuToolOutput:
    """Get a restaurant menu."""
    def operation(db: Session, _user: User) -> MenuToolOutput:
        from src.main import restaurant_menu as api_get_menu

        result = api_get_menu(restaurant_id=restaurant_id, db=db)
        return MenuToolOutput.model_validate(result.model_dump())

    return _run(ctx, operation)


@mcp_server.tool(structured_output=True)
def add_to_cart(
    ctx: Context,
    dish_id: Annotated[str, Field(min_length=1)],
    quantity: Annotated[int, Field(ge=1, le=99)] = 1,
    replace_dish_id: Annotated[str | None, Field(min_length=1)] = None,
) -> CartResponse:
    """Add a dish, or replace an existing cart dish when replace_dish_id is supplied."""
    if replace_dish_id is not None:
        return _run(ctx, lambda db, user: api_replace_cart_item(
            old_dish_id=replace_dish_id,
            payload=CartItemInput(dish_id=dish_id, quantity=quantity), db=db, user=user,
        ))
    return _run(ctx, lambda db, user: api_add_to_cart(
        CartItemInput(dish_id=dish_id, quantity=quantity), db=db, user=user,
    ))


@mcp_server.tool(structured_output=True)
def view_cart(ctx: Context) -> CartResponse:
    """View the authenticated user's active cart."""
    return _run(ctx, lambda db, user: api_view_cart(db=db, user=user))


@mcp_server.tool(structured_output=True)
def preview_order(ctx: Context) -> PreviewResponse:
    """Preview the authenticated user's cart and issue its expiring confirmation ID."""
    return _run(ctx, lambda db, user: api_preview_order(db=db, user=user))


@mcp_server.tool(structured_output=True)
def place_order(
    ctx: Context,
    confirmation_id: uuid.UUID,
    confirm_high_value: bool = False,
) -> OrderResponse:
    """Place the current cart using a valid, unused confirmation ID from preview_order."""
    return _run(ctx, lambda db, user: api_place_order(
        PlaceOrderInput(confirmation_id=confirmation_id, confirm_high_value=confirm_high_value),
        db=db, user=user,
    ))


@mcp_server.tool(structured_output=True)
def track_order(ctx: Context, order_id: uuid.UUID) -> TrackResponse:
    """Track an order owned by the authenticated user."""
    return _run(ctx, lambda db, user: api_track_order(order_id=order_id, db=db, user=user))


@mcp_server.tool(structured_output=True)
def cancel_order(ctx: Context, order_id: uuid.UUID) -> TrackResponse:
    """Cancel an eligible order owned by the authenticated user."""
    return _run(ctx, lambda db, user: api_cancel_order(order_id=order_id, db=db, user=user))
