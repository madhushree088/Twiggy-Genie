from types import SimpleNamespace
import uuid

import pytest
from fastapi import HTTPException
from mcp.server.transport_security import TransportSecurityMiddleware
from pydantic import ValidationError
from starlette.requests import Request

import src.mcp_server as mcp_module
from src.main import DishResponse, MenuResponse, app

EXPECTED_TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


def test_exactly_eight_typed_tools_are_registered_and_mounted():
    tools = mcp_module.mcp_server._tool_manager.list_tools()
    assert {tool.name for tool in tools} == EXPECTED_TOOLS
    assert len(tools) == 8
    assert all(tool.parameters.get("type") == "object" for tool in tools)
    assert all(tool.fn_metadata.output_schema is not None for tool in tools)
    assert all(tool.context_kwarg == "ctx" for tool in tools)
    mount = next(route for route in app.routes if getattr(route, "path", None) in {"", "/"})
    assert "/mcp" in {getattr(route, "path", None) for route in mount.app.routes}


@pytest.mark.asyncio
async def test_mcp_transport_security_allows_render_and_rejects_unlisted_hosts():
    settings = mcp_module.mcp_server.session_manager.security_settings
    assert settings.enable_dns_rebinding_protection is True
    assert settings.allowed_hosts == [
        "localhost:*",
        "127.0.0.1:*",
        "[::1]:*",
        "twiggy-genie-7d68.onrender.com",
    ]
    middleware = TransportSecurityMiddleware(settings)

    def request_for(host):
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "https",
            "path": "/mcp",
            "raw_path": b"/mcp",
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", host.encode("ascii")),
                (b"content-type", b"application/json"),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("localhost", 443),
        })

    allowed = await middleware.validate_request(
        request_for("twiggy-genie-7d68.onrender.com"), is_post=True
    )
    rejected = await middleware.validate_request(
        request_for("attacker.example"), is_post=True
    )

    assert allowed is None
    assert rejected is not None
    assert rejected.status_code == 421


def test_mcp_sdk_validates_tool_inputs():
    tools = {tool.name: tool for tool in mcp_module.mcp_server._tool_manager.list_tools()}
    add_arguments = tools["add_to_cart"].fn_metadata.arg_model
    with pytest.raises(ValidationError):
        add_arguments.model_validate({"dish_id": "D1", "quantity": 0})
    place_arguments = tools["place_order"].fn_metadata.arg_model
    with pytest.raises(ValidationError):
        place_arguments.model_validate({})
    with pytest.raises(ValidationError):
        place_arguments.model_validate({"confirmation_id": "not-a-uuid"})
    search_arguments = tools["search_restaurants"].fn_metadata.arg_model
    with pytest.raises(ValidationError):
        search_arguments.model_validate({"max_price": 1000})
    assert search_arguments.model_validate({"max_price": 5}).max_price == 5
    schema_text = str(tools["search_restaurants"].parameters)
    assert "price band" in schema_text and "not a rupee amount" in schema_text
    menu_arguments = tools["get_menu"].fn_metadata.arg_model
    assert menu_arguments.model_validate({"restaurant_id": "R1"}).restaurant_id == "R1"
    dish_query = menu_arguments.model_validate({"dish_query": "crab masala"})
    assert dish_query.dish_query == "crab masala"
    assert menu_arguments.model_validate({
        "dish_query": "crab masala", "restaurant_id": "Spice Kitchen 16",
    }).restaurant_id == "Spice Kitchen 16"


class FakeDb:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_mcp_authentication_requires_existing_bearer_token(monkeypatch):
    with pytest.raises(mcp_module.MCPToolError, match="Bearer token"):
        with mcp_module._authenticated_session(SimpleNamespace(headers={})):
            pass

    db = FakeDb()
    monkeypatch.setattr(mcp_module, "SessionLocal", lambda: db)
    monkeypatch.setattr(mcp_module, "authenticate_token", lambda _token, _db: (_ for _ in ()).throw(
        HTTPException(status_code=401, detail="Invalid bearer token")
    ))
    ctx = SimpleNamespace(headers={"authorization": "Bearer bad-token"})
    with pytest.raises(mcp_module.MCPToolError, match="Invalid bearer token"):
        with mcp_module._authenticated_session(ctx):
            pass
    assert db.closed


def test_mcp_selects_user_from_each_bearer_token(monkeypatch):
    user_one = SimpleNamespace(id="user-one")
    user_two = SimpleNamespace(id="user-two")
    tokens = {"token-one": user_one, "token-two": user_two}
    monkeypatch.setattr(mcp_module, "SessionLocal", FakeDb)
    monkeypatch.setattr(mcp_module, "authenticate_token", lambda token, _db: tokens[token])
    get_user_id = lambda _db, user: user.id
    first = mcp_module._run(SimpleNamespace(headers={"authorization": "Bearer token-one"}), get_user_id)
    second = mcp_module._run(SimpleNamespace(headers={"authorization": "Bearer token-two"}), get_user_id)
    assert first == "user-one"
    assert second == "user-two"


def test_place_order_tool_forwards_confirmation_and_authenticated_user(monkeypatch):
    db = FakeDb()
    owner = SimpleNamespace(id="preview-owner")
    captured = {}
    monkeypatch.setattr(mcp_module, "SessionLocal", lambda: db)
    monkeypatch.setattr(mcp_module, "authenticate_token", lambda token, _db: owner if token == "owner-token" else None)

    def place(payload, db, user):
        captured.update(payload=payload, db=db, user=user)
        return SimpleNamespace(order_id="order-id", status="PLACED", subtotal=10, delivery_charge=40, total=50)

    monkeypatch.setattr(mcp_module, "api_place_order", place)
    confirmation_id = uuid.uuid4()
    result = mcp_module.place_order(
        SimpleNamespace(headers={"authorization": "Bearer owner-token"}), confirmation_id
    )
    assert captured["payload"].confirmation_id == confirmation_id
    assert captured["user"] is owner
    assert result.order_id == "order-id"
    assert db.closed


@pytest.mark.parametrize("veg_type", ["veg", "egg", "eggetarian", "nonveg"])
def test_dish_response_validates_each_supported_veg_type(veg_type):
    dish = DishResponse(id="D1", name="Dish", price=100, veg_type=veg_type, jain_friendly=False,
                        spice_level=2, allergens=[], prep_minutes=10)
    assert dish.veg_type == veg_type


def test_mcp_get_menu_preserves_egg_category(monkeypatch):
    from src import main as main_module

    db = FakeDb()
    owner = SimpleNamespace(id="menu-owner")
    monkeypatch.setattr(mcp_module, "SessionLocal", lambda: db)
    monkeypatch.setattr(mcp_module, "authenticate_token", lambda _token, _db: owner)
    monkeypatch.setattr(main_module, "restaurant_menu", lambda restaurant_id, db: MenuResponse(
        restaurant_id=restaurant_id, restaurant_name="Egg Kitchen", dishes=[{
            "id": "D-EGG", "name": "Egg curry", "price": 140, "veg_type": "egg",
            "jain_friendly": False, "spice_level": 2, "allergens": ["egg"], "prep_minutes": 20,
        }],
    ))

    result = mcp_module.get_menu(SimpleNamespace(headers={"authorization": "Bearer menu-token"}), "R1")
    assert result.restaurant_id == "R1"
    assert result.dishes[0].veg_type == "egg"
    assert result.dishes[0].allergens == ["egg"]
    assert db.closed


def test_mcp_menu_attribute_discovery_uses_real_fields_and_profile_restrictions(monkeypatch):
    db = FakeDb()
    owner = SimpleNamespace(id="menu-attribute-owner")
    profile = SimpleNamespace(city="Mumbai", diet="jain", allergens=["peanut"])
    dishes = [
        (SimpleNamespace(id="D-JAIN", name="Mild Idli", price=120, veg_type="veg",
                         jain_friendly=True, spice_level=1, allergens=[], prep_minutes=12),
         SimpleNamespace(id="R1", name="Idli House", city="Mumbai")),
        (SimpleNamespace(id="D-NONJAIN", name="Spicy Curry", price=200, veg_type="veg",
                         jain_friendly=False, spice_level=5, allergens=[], prep_minutes=18),
         SimpleNamespace(id="R2", name="Curry House", city="Mumbai")),
        (SimpleNamespace(id="D-PEANUT", name="Peanut Idli", price=100, veg_type="veg",
                         jain_friendly=True, spice_level=1, allergens=["peanut"], prep_minutes=10),
         SimpleNamespace(id="R3", name="Idli House", city="Mumbai")),
    ]

    class Query:
        def __init__(self):
            self.filters = []

        def join(self, *_args):
            return self

        def filter(self, *criteria):
            self.filters.extend(criteria)
            return self

        def order_by(self, *_args):
            return self

        def all(self):
            return dishes

    query = Query()
    db.query = lambda *_args: query
    db.get = lambda model, user_id: profile if model is mcp_module.Profile else None
    monkeypatch.setattr(mcp_module, "SessionLocal", lambda: db)
    monkeypatch.setattr(mcp_module, "authenticate_token", lambda _token, _db: owner)

    result = mcp_module.get_menu(
        SimpleNamespace(headers={"authorization": "Bearer menu-token"}),
        max_spice_level=2, max_prep_minutes=20, max_dish_price=150,
    )
    assert [dish.id for dish in result.matches] == ["D-JAIN"]
    assert len(query.filters) >= 4  # city/open plus the requested menu attribute bounds
    assert db.closed


