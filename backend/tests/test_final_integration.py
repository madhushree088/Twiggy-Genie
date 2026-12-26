"""Real PostgreSQL/API/MCP journeys run only in the runner's isolated schema."""
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import or_
from fastapi.testclient import TestClient

import src.main as main_module
import src.mcp_server as mcp_module
from src.db import SessionLocal, get_db
from src.main import app
from src.models import (
    ApiToken, Cart, CartItem, Dish, GroupOrder, GroupOrderParticipant,
    Order, OrderConfirmation, OrderItem, Profile, User,
)


@pytest.fixture
def real_api(monkeypatch):
    original_override = app.dependency_overrides.pop(get_db, None)
    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        if original_override is not None:
            monkeypatch.setitem(app.dependency_overrides, get_db, original_override)


def register(client, *, name="Automated Test", diet="veg", city="Bengaluru", allergens=None,
             tracked_user_ids=None):
    email = f"qa-{uuid.uuid4().hex}@twiggy.test"
    response = client.post("/api/auth/register", json={
        "full_name": name,
        "email": email,
        "password": "test-password-123",
    })
    assert response.status_code == 201, response.text
    token = response.json()["token"]
    if tracked_user_ids is not None:
        account = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert account.status_code == 200
        tracked_user_ids.add(uuid.UUID(account.json()["user_id"]))
    profile = client.put(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": 5000,
            "delivery_address": {"city": city},
        },
    )
    assert profile.status_code == 200, profile.text
    return {"email": email, "token": token}


@pytest.fixture
def cleanup_tracked_test_users():
    user_ids = set()
    yield user_ids
    if not user_ids:
        return
    with SessionLocal() as db:
        groups = db.query(GroupOrder.id).outerjoin(
            GroupOrderParticipant, GroupOrderParticipant.group_id == GroupOrder.id
        ).filter(or_(
            GroupOrder.host_user_id.in_(user_ids),
            GroupOrderParticipant.user_id.in_(user_ids),
        )).all()
        group_ids = [row[0] for row in groups]
        if group_ids:
            db.query(GroupOrder).filter(GroupOrder.id.in_(group_ids)).delete(synchronize_session=False)

        order_ids = [row[0] for row in db.query(Order.id).filter(Order.user_id.in_(user_ids)).all()]
        cart_ids = [row[0] for row in db.query(Cart.id).filter(Cart.user_id.in_(user_ids)).all()]
        db.query(OrderConfirmation).filter(OrderConfirmation.user_id.in_(user_ids)).delete(synchronize_session=False)
        if order_ids:
            db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).delete(synchronize_session=False)
            db.query(Order).filter(Order.id.in_(order_ids)).delete(synchronize_session=False)
        if cart_ids:
            db.query(CartItem).filter(CartItem.cart_id.in_(cart_ids)).delete(synchronize_session=False)
            db.query(Cart).filter(Cart.id.in_(cart_ids)).delete(synchronize_session=False)
        db.query(ApiToken).filter(ApiToken.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(Profile).filter(Profile.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.commit()


def test_real_api_auth_restaurants_cart_checkout_and_user_scoped_orders(real_api):
    client = real_api
    first = register(client)
    second = register(client, name="Isolated User", city="Mumbai")

    login = client.post("/api/auth/login", json={
        "email": first["email"],
        "password": "test-password-123",
    })
    assert login.status_code == 200
    first["token"] = login.json()["token"]
    first_headers = {"Authorization": f"Bearer {first['token']}"}
    second_headers = {"Authorization": f"Bearer {second['token']}"}

    listing = client.get("/api/restaurants", params={
        "city": "Bengaluru", "cuisine": "South Indian", "vegetarian": "true",
        "min_price": 1, "max_price": 3, "min_rating": 4,
    })
    assert listing.status_code == 200
    assert listing.json() and all(row["city"] == "Bengaluru" for row in listing.json())
    restaurant_id = listing.json()[0]["id"]
    menu = client.get(f"/api/restaurants/{restaurant_id}/menu")
    assert menu.status_code == 200 and menu.json()["dishes"]
    dish = next(row for row in menu.json()["dishes"] if row["veg_type"] == "veg")

    empty_cart = client.get("/api/cart", headers=first_headers)
    assert empty_cart.status_code == 200 and empty_cart.json()["items"] == []
    added = client.post("/api/cart/items", headers=first_headers, json={
        "dish_id": dish["id"], "quantity": 1,
    })
    assert added.status_code == 200
    assert added.json()["subtotal"] == dish["price"]
    assert added.json()["total"] == dish["price"] + 40

    updated = client.patch(
        f"/api/cart/items/{dish['id']}", headers=first_headers, json={"quantity": 2},
    )
    assert updated.status_code == 200 and updated.json()["items"][0]["quantity"] == 2
    assert updated.json()["subtotal"] == dish["price"] * 2
    removed = client.delete(f"/api/cart/items/{dish['id']}", headers=first_headers)
    assert removed.status_code == 200 and removed.json()["total"] == 0

    client.post("/api/cart/items", headers=first_headers, json={"dish_id": dish["id"], "quantity": 1})
    preview = client.post("/api/orders/preview", headers=first_headers, json={})
    assert preview.status_code == 200
    assert preview.json()["total"] == dish["price"] + 40
    other_user_placement = client.post("/api/orders", headers=second_headers, json={
        "confirmation_id": preview.json()["confirmation_id"],
    })
    assert other_user_placement.status_code == 400
    placed = client.post("/api/orders", headers=first_headers, json={
        "confirmation_id": preview.json()["confirmation_id"],
    })
    assert placed.status_code == 201
    assert client.get("/api/orders", headers=second_headers).json() == []
    history = client.get("/api/orders", headers=first_headers)
    assert history.status_code == 200
    order = next(row for row in history.json() if row["order_id"] == placed.json()["order_id"])
    assert order["items"][0]["dish_id"] == dish["id"]
    assert order["items"][0]["quantity"] == 1
    assert client.get(
        f"/api/orders/{order['order_id']}/track", headers=second_headers,
    ).status_code == 404
    assert client.get(
        f"/api/orders/{order['order_id']}/track", headers=first_headers,
    ).status_code == 200
    cancelled = client.post(
        f"/api/orders/{order['order_id']}/cancel", headers=first_headers, json={},
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"


def test_group_order_invites_shared_items_ownership_status_and_existing_checkout(real_api, cleanup_tracked_test_users):
    client = real_api
    test_user_ids = cleanup_tracked_test_users
    host = register(client, name="Group Host", tracked_user_ids=test_user_ids)
    guest = register(client, name="Group Guest", tracked_user_ids=test_user_ids)
    outsider = register(client, name="Group Outsider", tracked_user_ids=test_user_ids)
    host_headers = {"Authorization": f"Bearer {host['token']}"}
    guest_headers = {"Authorization": f"Bearer {guest['token']}"}
    outsider_headers = {"Authorization": f"Bearer {outsider['token']}"}

    restaurants = client.get("/api/restaurants", params={"city": "Bengaluru"}).json()
    open_menus = [
        client.get(f"/api/restaurants/{restaurant['id']}/menu").json()
        for restaurant in restaurants if restaurant["is_open"]
    ]
    veg_dishes = sorted(
        (dish for menu in open_menus for dish in menu["dishes"] if dish["veg_type"] == "veg"),
        key=lambda dish: (dish["price"], dish["id"]),
    )
    individual_dish, host_dish, guest_dish = veg_dishes[:3]
    nonveg_dish = next(dish for menu in open_menus for dish in menu["dishes"] if dish["veg_type"] == "nonveg")

    # First prove the existing one-person cart and checkout path still works.
    individual_added = client.post("/api/cart/items", headers=host_headers,
                                   json={"dish_id": individual_dish["id"], "quantity": 1})
    assert individual_added.status_code == 200, individual_added.text
    individual_preview = client.post("/api/orders/preview", headers=host_headers, json={})
    assert individual_preview.status_code == 200, individual_preview.text
    individual_order = client.post("/api/orders", headers=host_headers, json={
        "confirmation_id": individual_preview.json()["confirmation_id"],
        "confirm_high_value": True,
    })
    assert individual_order.status_code == 201, individual_order.text

    created = client.post("/api/groups", headers=host_headers, json={})
    assert created.status_code == 201, created.text
    invitation = created.json()["invitation_token"]
    assert len(invitation) >= 40
    assert created.json()["status"] == "open"
    assert all("email" not in participant for participant in created.json()["participants"])
    group_id = created.json()["group_id"]

    assert client.get(f"/api/groups/{group_id}", headers=outsider_headers).status_code == 403
    assert client.post("/api/groups/join", headers=guest_headers,
                       json={"invitation_token": "x" * 43}).status_code == 404
    joined = client.post("/api/groups/join", headers=guest_headers,
                         json={"invitation_token": invitation})
    assert joined.status_code == 200 and len(joined.json()["participants"]) == 2

    host_added = client.post(f"/api/groups/{group_id}/items", headers=host_headers,
                             json={"dish_id": host_dish["id"], "quantity": 1})
    assert host_added.status_code == 200, host_added.text
    host_item = next(item for item in host_added.json()["items"] if item["user_id"] == created.json()["host_user_id"])
    assert client.patch(f"/api/groups/{group_id}/items/{host_item['item_id']}",
                        headers=guest_headers, json={"quantity": 5}).status_code == 404
    assert client.delete(f"/api/groups/{group_id}/items/{host_item['item_id']}",
                         headers=guest_headers).status_code == 404
    assert client.post(f"/api/groups/{group_id}/items", headers=guest_headers,
                       json={"dish_id": nonveg_dish["id"], "quantity": 1}).status_code == 409

    guest_added = client.post(f"/api/groups/{group_id}/items", headers=guest_headers,
                              json={"dish_id": guest_dish["id"], "quantity": 1})
    assert guest_added.status_code == 200
    guest_item = next(item for item in guest_added.json()["items"] if item["user_id"] != created.json()["host_user_id"])
    guest_updated = client.patch(f"/api/groups/{group_id}/items/{guest_item['item_id']}",
                                 headers=guest_headers, json={"quantity": 2})
    assert guest_updated.status_code == 200
    assert next(item for item in guest_updated.json()["items"] if item["item_id"] == guest_item["item_id"])["quantity"] == 2
    assert len(guest_updated.json()["participants"]) == 2
    assert guest_updated.json()["total"] == host_dish["price"] + guest_dish["price"] * 2 + 40
    participant_subtotals = {row["user_id"]: row["subtotal"] for row in guest_updated.json()["participants"]}
    assert participant_subtotals[created.json()["host_user_id"]] == host_dish["price"]
    assert participant_subtotals[guest_item["user_id"]] == guest_dish["price"] * 2
    assert {item["dish_id"] for item in guest_updated.json()["items"]} == {host_dish["id"], guest_dish["id"]}
    assert client.post(f"/api/groups/{group_id}/submit", headers=guest_headers, json={}).status_code == 403

    submitted = client.post(f"/api/groups/{group_id}/submit", headers=host_headers,
                            json={"confirm_high_value": True})
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()["status"] == "submitted"
    assert client.get(f"/api/groups/{group_id}", headers=guest_headers).json()["status"] == "submitted"
    assert client.delete(f"/api/groups/{group_id}/items/{guest_item['item_id']}",
                         headers=guest_headers).status_code == 409
    host_orders = client.get("/api/orders", headers=host_headers).json()
    host_order_ids = {str(row["order_id"]) for row in host_orders}
    assert submitted.json()["order_id"] in host_order_ids
    assert individual_order.json()["order_id"] in host_order_ids
    tracked = client.get(f"/api/orders/{submitted.json()['order_id']}/track", headers=host_headers)
    assert tracked.status_code == 200 and tracked.json()["status"] == "PLACED"

    second_group_response = client.post("/api/groups", headers=host_headers, json={})
    assert second_group_response.status_code == 201
    second_group = second_group_response.json()
    second_join = client.post("/api/groups/join", headers=guest_headers,
                              json={"invitation_token": second_group["invitation_token"]})
    assert second_join.status_code == 200
    assert client.post(f"/api/groups/{second_group['group_id']}/cancel",
                       headers=guest_headers, json={}).status_code == 403
    cancelled = client.post(f"/api/groups/{second_group['group_id']}/cancel",
                            headers=host_headers, json={})
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"


def test_mcp_executes_all_eight_tools_against_real_isolated_database(real_api):
    client = real_api
    account = register(client)
    ctx = SimpleNamespace(headers={"authorization": f"Bearer {account['token']}"})
    tools = mcp_module.mcp_server._tool_manager.list_tools()
    expected = {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order",
    }
    assert len(tools) == 8 and {tool.name for tool in tools} == expected

    restaurants = mcp_module.search_restaurants(
        ctx, city="Bengaluru", cuisine="South Indian", vegetarian=True,
    )
    assert restaurants
    menu = mcp_module.get_menu(ctx, restaurants[0].id)
    dish = next(row for row in menu.dishes if row.veg_type == "veg")
    assert mcp_module.get_menu(ctx, restaurants[0].id).matches == []
    cart = mcp_module.add_to_cart(ctx, dish.id, quantity=1)
    assert cart.items[0].dish_id == dish.id
    assert mcp_module.view_cart(ctx).items[0].dish_id == dish.id
    preview = mcp_module.preview_order(ctx)
    placed = mcp_module.place_order(ctx, preview.confirmation_id)
    tracked = mcp_module.track_order(ctx, placed.order_id)
    assert tracked.status == "PLACED"
    cancelled = mcp_module.cancel_order(ctx, placed.order_id)
    assert cancelled.status == "CANCELLED"


def test_dish_search_finds_recommendation_rows_and_restaurant_variants(real_api):
    client = real_api
    account = register(client, diet="nonveg", city="Hyderabad")
    headers = {"Authorization": f"Bearer {account['token']}"}
    recommendations = client.get(
        "/api/recommendations/time", headers=headers,
    )
    assert recommendations.status_code == 200, recommendations.text
    recommended = recommendations.json()["dishes"]
    expected_examples = [
        ("Masala Dosa (Large)", "Tiffin Hub 10", 409),
        ("Crab Masala (Special)", "Spice Kitchen 16", 592),
        ("Crab Masala (Large)", "Spice Kitchen 16", 395),
        ("Hyderabadi Chicken Biryani (Combo)", "Urban Express 28", 409),
    ]
    for dish_name, restaurant_name, price in expected_examples:
        assert any(
            dish["name"] == dish_name and dish["restaurant_name"] == restaurant_name
            and dish["price"] == price for dish in recommended
        )

    ctx = SimpleNamespace(headers={"authorization": f"Bearer {account['token']}"})
    masala_matches = mcp_module.get_menu(ctx, dish_query="masala dosa").matches
    assert any(
        (row.name, row.restaurant_name, row.price)
        == ("Masala Dosa (Large)", "Tiffin Hub 10", 409.0)
        for row in masala_matches
    )
    assert all(row.city == "Hyderabad" for row in masala_matches)

    biryani_matches = mcp_module.get_menu(ctx, dish_query="Hyderabadi Chicken Biryani").matches
    assert any(
        (row.name, row.restaurant_name, row.price)
        == ("Hyderabadi Chicken Biryani (Combo)", "Urban Express 28", 409.0)
        for row in biryani_matches
    )

    crab_matches = mcp_module.get_menu(ctx, dish_query="Crab Masala").matches
    crab_options = {
        (row.name, row.restaurant_name, row.price) for row in crab_matches
    }
    assert ("Crab Masala (Special)", "Spice Kitchen 16", 592.0) in crab_options
    assert ("Crab Masala (Large)", "Spice Kitchen 16", 395.0) in crab_options

    selected_restaurant = mcp_module.get_menu(
        ctx, restaurant_id="Spice Kitchen 16", dish_query="Crab Masala",
    )
    assert {(row.name, row.price) for row in selected_restaurant.matches} >= {
        ("Crab Masala (Special)", 592.0), ("Crab Masala (Large)", 395.0),
    }

    vegetarian = register(client, diet="veg", city="Hyderabad")
    vegetarian_ctx = SimpleNamespace(headers={"authorization": f"Bearer {vegetarian['token']}"})
    assert mcp_module.get_menu(vegetarian_ctx, dish_query="Crab Masala").matches == []

    shellfish_sensitive = register(
        client, diet="nonveg", city="Hyderabad", allergens=["shellfish"],
    )
    allergy_ctx = SimpleNamespace(headers={"authorization": f"Bearer {shellfish_sensitive['token']}"})
    assert mcp_module.get_menu(allergy_ctx, dish_query="Crab Masala").matches == []

    bengaluru = register(client, diet="nonveg", city="Bengaluru")
    bengaluru_ctx = SimpleNamespace(headers={"authorization": f"Bearer {bengaluru['token']}"})
    city_matches = mcp_module.get_menu(bengaluru_ctx, dish_query="Crab Masala").matches
    assert all(row.city == "Bengaluru" for row in city_matches)
    assert not any(row.restaurant_name == "Spice Kitchen 16" for row in city_matches)


def test_high_value_order_requires_explicit_confirmation(real_api):
    client = real_api
    account = register(client)
    headers = {"Authorization": f"Bearer {account['token']}"}
    dish_id = f"QA-{uuid.uuid4().hex}"
    with SessionLocal() as db:
        db.add(Dish(
            id=dish_id, restaurant_id="R001", name="Test-only high-value dish",
            veg_type="veg", jain_friendly=False, spice_level=1, allergens=[],
            price=2100, prep_minutes=10, rating=4,
        ))
        db.commit()

    assert client.post("/api/cart/items", headers=headers, json={
        "dish_id": dish_id, "quantity": 1,
    }).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers, json={})
    assert preview.status_code == 200
    assert preview.json()["requires_additional_confirmation"] is True
    payload = {"confirmation_id": preview.json()["confirmation_id"]}
    assert client.post("/api/orders", headers=headers, json=payload).status_code == 409
    payload["confirm_high_value"] = True
    placed = client.post("/api/orders", headers=headers, json=payload)
    assert placed.status_code == 201


def test_deterministic_multi_turn_chat_calls_real_mcp_tools(real_api, monkeypatch):
    client = real_api
    account = register(client)
    calls = []

    class DeterministicAgent:
        async def respond(self, **kwargs):
            ctx = SimpleNamespace(headers={
                "authorization": f"Bearer {kwargs['access_token']}",
            })
            if kwargs["message"] == "Find South Indian places":
                result = mcp_module.search_restaurants(
                    ctx, city="Bengaluru", cuisine="South Indian", vegetarian=True,
                )
                calls.append(("search_restaurants", kwargs["thread_id"]))
                return {"response": result[0].name, "tool_calls": 1, "tool_trace": [
                    {"name": "search_restaurants", "executed": True, "success": True},
                ]}
            result = mcp_module.get_menu(ctx, "R001")
            calls.append(("get_menu", kwargs["thread_id"]))
            return {"response": result.restaurant_name, "tool_calls": 1, "tool_trace": [
                {"name": "get_menu", "executed": True, "success": True},
            ]}

    monkeypatch.setattr(main_module, "_agent_service", DeterministicAgent())
    headers = {"Authorization": f"Bearer {account['token']}"}
    first = client.post("/api/agent/chat", headers=headers, json={
        "message": "Find South Indian places", "thread_id": "deterministic-test-thread",
    })
    second = client.post("/api/agent/chat", headers=headers, json={
        "message": "Show me the menu", "thread_id": "deterministic-test-thread",
    })
    assert first.status_code == second.status_code == 200
    assert calls == [
        ("search_restaurants", "deterministic-test-thread"),
        ("get_menu", "deterministic-test-thread"),
    ]
    assert first.json()["tool_trace"][0]["name"] == "search_restaurants"
    assert second.json()["tool_trace"][0]["name"] == "get_menu"
