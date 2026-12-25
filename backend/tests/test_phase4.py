import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from src.commerce import (
    CartItemInput, PlaceOrderInput, QuantityInput, add_to_cart, cancel_order,
    list_orders, place_order, preview_order, remove_cart_item, stream_order_tracking, track_order,
    update_cart_quantity, view_cart,
)
from src.db import SessionLocal, create_tables
from src.models import (
    Cart, CartItem, Dish, Order, OrderConfirmation, OrderItem, Profile, Restaurant, User,
)


@pytest.fixture
def commerce_context():
    create_tables()
    suffix = uuid.uuid4().hex
    user = User(email=f"phase4-{suffix}@twiggy.test", password_hash="test")
    other = User(email=f"phase4-other-{suffix}@twiggy.test", password_hash="test")
    restaurant = Restaurant(id=f"P4R-{suffix}", name="Phase Four Kitchen", city="Test",
        cuisine="Test", description="fixture", lat=0, lng=0, rating=4.0,
        open_hours="00:00-23:59", is_open=True, price_band=1)
    closed_restaurant = Restaurant(id=f"P4C-{suffix}", name="Closed Kitchen", city="Test",
        cuisine="Test", description="fixture", lat=0, lng=0, rating=4.0,
        open_hours="00:00-23:59", is_open=False, price_band=1)
    dish = Dish(id=f"P4D-{suffix}", restaurant_id=restaurant.id, name="Plain meal",
        veg_type="nonveg", jain_friendly=False, spice_level=1, allergens=[], price=100,
        prep_minutes=10, rating=4.0)
    unsafe_dish = Dish(id=f"P4A-{suffix}", restaurant_id=restaurant.id, name="Peanut meal",
        veg_type="veg", jain_friendly=True, spice_level=1, allergens=["peanut"], price=75,
        prep_minutes=10, rating=4.0)
    closed_dish = Dish(id=f"P4X-{suffix}", restaurant_id=closed_restaurant.id, name="Closed meal",
        veg_type="veg", jain_friendly=True, spice_level=1, allergens=[], price=50,
        prep_minutes=10, rating=4.0)
    with SessionLocal() as db:
        db.add_all([user, other, restaurant, closed_restaurant])
        db.flush()
        db.add_all([
            Profile(user_id=user.id, diet="nonveg", allergens=["peanut"], city="Test", budget=500, delivery_address={"city": "Test"}),
            Profile(user_id=other.id, diet="nonveg", allergens=[], city="Test", budget=500, delivery_address={}),
            dish, unsafe_dish, closed_dish,
        ])
        db.commit()
        user_id, other_id = user.id, other.id
        context = SimpleNamespace(user_id=user_id, other_id=other_id, dish_id=dish.id,
                                  unsafe_dish_id=unsafe_dish.id, closed_dish_id=closed_dish.id,
                                  restaurant_id=restaurant.id)
    yield context
    with SessionLocal() as db:
        cart_ids = [row.id for row in db.query(Cart).filter(Cart.user_id.in_([user_id, other_id])).all()]
        order_ids = [row.id for row in db.query(Order).filter(Order.user_id.in_([user_id, other_id])).all()]
        if order_ids:
            db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).delete(synchronize_session=False)
            db.query(Order).filter(Order.id.in_(order_ids)).delete(synchronize_session=False)
        if cart_ids:
            db.query(OrderConfirmation).filter(OrderConfirmation.cart_id.in_(cart_ids)).delete(synchronize_session=False)
            db.query(CartItem).filter(CartItem.cart_id.in_(cart_ids)).delete(synchronize_session=False)
            db.query(Cart).filter(Cart.id.in_(cart_ids)).delete(synchronize_session=False)
        db.query(Profile).filter(Profile.user_id.in_([user_id, other_id])).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_([user_id, other_id])).delete(synchronize_session=False)
        db.query(Dish).filter(Dish.id.in_([context.dish_id, context.unsafe_dish_id, context.closed_dish_id])).delete(synchronize_session=False)
        db.query(Restaurant).filter(Restaurant.id.in_([context.restaurant_id, f"P4C-{context.restaurant_id[4:]}"])).delete(synchronize_session=False)
        db.commit()


def users(db, context):
    return db.get(User, context.user_id), db.get(User, context.other_id)


def test_cart_add_view_update_remove_and_user_isolation(commerce_context):
    with SessionLocal() as db:
        user, other = users(db, commerce_context)
        result = add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=2), db, user)
        assert (result.subtotal, result.delivery_charge, result.total) == (200.0, 40.0, 240.0)
        assert view_cart(db, user).items[0].quantity == 2
        assert view_cart(db, other).items == []
        result = update_cart_quantity(commerce_context.dish_id, QuantityInput(quantity=3), db, user)
        assert result.total == 340.0
        with pytest.raises(HTTPException) as error:
            update_cart_quantity(commerce_context.dish_id, QuantityInput(quantity=4), db, other)
        assert error.value.status_code == 404
        result = remove_cart_item(commerce_context.dish_id, db, user)
        assert (result.subtotal, result.delivery_charge, result.total) == (0.0, 0.0, 0.0)


def test_profile_and_closed_restaurant_rules(commerce_context):
    with SessionLocal() as db:
        user, _ = users(db, commerce_context)
        for dish_id in (commerce_context.unsafe_dish_id, commerce_context.closed_dish_id):
            with pytest.raises(HTTPException) as error:
                add_to_cart(CartItemInput(dish_id=dish_id, quantity=1), db, user)
            assert error.value.status_code == 409


def test_preview_confirmation_validation_and_single_use_placement(commerce_context):
    with SessionLocal() as db:
        user, other = users(db, commerce_context)
        add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=2), db, user)
        preview = preview_order(db, user)
        assert preview.total == 240.0
        with pytest.raises(HTTPException) as error:
            place_order(PlaceOrderInput(confirmation_id=uuid.uuid4()), db, user)
        assert error.value.status_code == 400
        with pytest.raises(HTTPException) as error:
            place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, other)
        assert error.value.status_code == 400
        order = place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, user)
        assert order.status == "PLACED" and order.total == 240.0
        with pytest.raises(HTTPException) as error:
            place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, user)
        assert error.value.status_code == 409


def test_order_history_returns_persisted_orders_for_only_the_authenticated_user(commerce_context):
    with SessionLocal() as db:
        user, other = users(db, commerce_context)
        placed = {}
        for owner in (user, other):
            add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=2), db, owner)
            preview = preview_order(db, owner)
            placed[owner.id] = place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, owner)

        own_history = list_orders(db, user)
        other_history = list_orders(db, other)

        assert [order.order_id for order in own_history] == [placed[user.id].order_id]
        assert [order.order_id for order in other_history] == [placed[other.id].order_id]
        assert own_history[0].total == 240.0
        assert [item.model_dump() for item in own_history[0].items] == [{
            "dish_id": commerce_context.dish_id,
            "name": "Plain meal",
            "quantity": 2,
            "unit_price": 100.0,
            "line_total": 200.0,
        }]


def test_expired_and_stale_confirmation_ids_are_rejected(commerce_context):
    with SessionLocal() as db:
        user, _ = users(db, commerce_context)
        add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=1), db, user)
        expired_preview = preview_order(db, user)
        confirmation = db.get(OrderConfirmation, expired_preview.confirmation_id)
        confirmation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        with pytest.raises(HTTPException) as error:
            place_order(PlaceOrderInput(confirmation_id=expired_preview.confirmation_id), db, user)
        assert error.value.status_code == 409
        fresh_preview = preview_order(db, user)
        update_cart_quantity(commerce_context.dish_id, QuantityInput(quantity=2), db, user)
        with pytest.raises(HTTPException) as error:
            place_order(PlaceOrderInput(confirmation_id=fresh_preview.confirmation_id), db, user)
        assert error.value.status_code == 409


def test_order_tracking_lifecycle_and_cancellation(commerce_context):
    with SessionLocal() as db:
        user, other = users(db, commerce_context)
        add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=1), db, user)
        preview = preview_order(db, user)
        order = place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, user)
        with pytest.raises(HTTPException) as error:
            track_order(order.order_id, db, other)
        assert error.value.status_code == 404
        statuses = [track_order(order.order_id, db, user).status for _ in range(5)]
        assert statuses == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
        with pytest.raises(HTTPException) as error:
            cancel_order(order.order_id, db, user)
        assert error.value.status_code == 409

        add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=1), db, user)
        preview = preview_order(db, user)
        cancellable = place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, user)
        assert cancel_order(cancellable.order_id, db, user).status == "CANCELLED"


@pytest.mark.asyncio
async def test_live_order_stream_advances_simulator_and_sends_order_details(commerce_context, monkeypatch):
    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(asyncio, "sleep", no_wait)
    with SessionLocal() as db:
        user, other = users(db, commerce_context)
        add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=2), db, user)
        preview = preview_order(db, user)
        order = place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, user)

        with pytest.raises(HTTPException) as error:
            await stream_order_tracking(order.order_id, db, other)
        assert error.value.status_code == 404

        response = await stream_order_tracking(order.order_id, db, user)
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk.decode() if isinstance(chunk, bytes) else chunk)
        events = [
            json.loads(line[6:])
            for line in "".join(chunks).splitlines()
            if line.startswith("data: ")
        ]

        assert [event["status"] for event in events if event["type"] == "status"] == [
            "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED",
        ]
        assert events[0]["items"] == [{
            "dish_id": commerce_context.dish_id,
            "name": "Plain meal",
            "quantity": 2,
            "unit_price": 100.0,
            "line_total": 200.0,
        }]
        assert events[0]["created_at"]
        assert events[-2]["updated_at"]
        assert events[-1] == {
            "type": "complete",
            "order_id": str(order.order_id),
            "status": "DELIVERED",
        }


@pytest.mark.asyncio
async def test_live_order_stream_reports_cancellation_as_terminal(commerce_context, monkeypatch):
    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(asyncio, "sleep", no_wait)
    with SessionLocal() as db:
        user, _ = users(db, commerce_context)
        add_to_cart(CartItemInput(dish_id=commerce_context.dish_id, quantity=1), db, user)
        preview = preview_order(db, user)
        order = place_order(PlaceOrderInput(confirmation_id=preview.confirmation_id), db, user)
        cancel_order(order.order_id, db, user)

        response = await stream_order_tracking(order.order_id, db, user)
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk.decode() if isinstance(chunk, bytes) else chunk)
        events = [
            json.loads(line[6:])
            for line in "".join(chunks).splitlines()
            if line.startswith("data: ")
        ]

        assert [event["status"] for event in events if event["type"] == "status"] == ["CANCELLED"]
        assert events[-1]["status"] == "CANCELLED"
