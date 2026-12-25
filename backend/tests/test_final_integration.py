"""Real PostgreSQL/API/MCP journeys run only in the runner's isolated schema."""
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import src.main as main_module
import src.mcp_server as mcp_module
from src.db import SessionLocal, get_db
from src.main import app
from src.models import Dish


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


def register(client, *, name="Automated Test", diet="veg", city="Bengaluru", allergens=None):
    email = f"qa-{uuid.uuid4().hex}@twiggy.test"
    response = client.post("/api/auth/register", json={
        "full_name": name,
        "email": email,
        "password": "test-password-123",
    })
    assert response.status_code == 201, response.text
    token = response.json()["token"]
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
    cart = mcp_module.add_to_cart(ctx, dish.id, quantity=1)
    assert cart.items[0].dish_id == dish.id
    assert mcp_module.view_cart(ctx).items[0].dish_id == dish.id
    preview = mcp_module.preview_order(ctx)
    placed = mcp_module.place_order(ctx, preview.confirmation_id)
    tracked = mcp_module.track_order(ctx, placed.order_id)
    assert tracked.status == "PLACED"
    cancelled = mcp_module.cancel_order(ctx, placed.order_id)
    assert cancelled.status == "CANCELLED"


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
