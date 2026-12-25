"""Authenticated cart and order APIs with server-side ordering safeguards."""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from src.auth import get_current_user
from src.db import SessionLocal, get_db
from src.models import Cart, CartItem, Dish, Order, OrderConfirmation, OrderItem, Profile, Restaurant, User

router = APIRouter(prefix="/api", tags=["cart and orders"])
logger = logging.getLogger(__name__)
DELIVERY_CHARGE = Decimal("40.00")
CONFIRMATION_TTL = timedelta(minutes=10)
ORDER_STATUSES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
ORDER_TRACKING_INTERVAL_SECONDS = 2


class CartItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: str = Field(min_length=1)
    quantity: int = Field(ge=1, le=99)


class QuantityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(ge=1, le=99)


class CartLine(BaseModel):
    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    unit_price: float
    line_total: float


class CartResponse(BaseModel):
    cart_id: uuid.UUID | None
    items: list[CartLine]
    subtotal: float
    delivery_charge: float
    total: float


class PreviewResponse(CartResponse):
    confirmation_id: uuid.UUID
    expires_at: datetime
    requires_additional_confirmation: bool


class PlaceOrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: uuid.UUID
    confirm_high_value: bool = False


class OrderResponse(BaseModel):
    order_id: uuid.UUID
    status: str
    subtotal: float
    delivery_charge: float
    total: float


class OrderHistoryItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float
    line_total: float


class OrderHistoryResponse(BaseModel):
    order_id: uuid.UUID
    status: str
    total: float
    created_at: datetime
    updated_at: datetime
    items: list[OrderHistoryItem]


class TrackResponse(BaseModel):
    order_id: uuid.UUID
    status: str
    lifecycle: list[str]


def _advance_order_status(order: Order) -> bool:
    if order.status not in ORDER_STATUSES or order.status == "DELIVERED":
        return False
    order.status = ORDER_STATUSES[ORDER_STATUSES.index(order.status) + 1]
    order.updated_at = datetime.now(timezone.utc)
    return True


def _order_tracking_snapshot(db: Session, order: Order) -> dict:
    items = db.query(OrderItem, Dish).join(
        Dish, OrderItem.dish_id == Dish.id
    ).filter(OrderItem.order_id == order.id).order_by(OrderItem.id).all()
    return {
        "type": "status",
        "order_id": str(order.id),
        "status": order.status,
        "lifecycle": list(ORDER_STATUSES),
        "total": float(order.total),
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        "items": [
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price),
                "line_total": float(item.unit_price * item.quantity),
            }
            for item, dish in items
        ],
    }


def _profile(db: Session, user: User) -> Profile:
    profile = db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=409, detail="User profile is required for ordering")
    return profile


def _active_cart(db: Session, user: User, *, create: bool = False, lock: bool = False) -> Cart | None:
    query = db.query(Cart).filter(Cart.user_id == user.id, Cart.status == "active")
    if lock:
        query = query.with_for_update()
    cart = query.first()
    if cart is None and create:
        # Serialize cart creation per user; the partial unique index remains the final guard.
        db.query(User).filter(User.id == user.id).with_for_update().first()
        cart = db.query(Cart).filter(Cart.user_id == user.id, Cart.status == "active").with_for_update().first()
        if cart is None:
            cart = Cart(user_id=user.id, status="active")
            db.add(cart)
            db.flush()
    return cart


def _allowed(profile: Profile, dish: Dish) -> bool:
    if profile.diet == "veg" and dish.veg_type != "veg":
        return False
    if profile.diet == "jain" and (dish.veg_type != "veg" or not dish.jain_friendly):
        return False
    if profile.diet == "eggetarian" and dish.veg_type == "nonveg":
        return False
    allergens = {item.casefold() for item in (profile.allergens or [])}
    return not allergens.intersection(item.casefold() for item in (dish.allergens or []))


def _orderable_dish(db: Session, user: User, dish_id: str) -> Dish:
    profile = _profile(db, user)
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    if not restaurant.is_open:
        raise HTTPException(status_code=409, detail="Closed restaurants cannot accept orders")
    if not _allowed(profile, dish):
        raise HTTPException(status_code=409, detail="Dish violates profile dietary or allergen restrictions")
    return dish


def _cart_lines(db: Session, cart: Cart) -> tuple[list[CartLine], Decimal]:
    rows = db.query(CartItem, Dish, Restaurant).join(Dish, CartItem.dish_id == Dish.id).join(
        Restaurant, Dish.restaurant_id == Restaurant.id
    ).filter(CartItem.cart_id == cart.id).order_by(Dish.id).all()
    lines: list[CartLine] = []
    subtotal = Decimal("0.00")
    for item, dish, restaurant in rows:
        unit_price = Decimal(dish.price)
        line_total = unit_price * item.quantity
        subtotal += line_total
        lines.append(CartLine(
            dish_id=dish.id, name=dish.name, restaurant_id=restaurant.id,
            restaurant_name=restaurant.name, quantity=item.quantity,
            unit_price=float(unit_price), line_total=float(line_total),
        ))
    return lines, subtotal.quantize(Decimal("0.01"))


def _cart_totals(cart_id: uuid.UUID | None, lines: list[CartLine], subtotal: Decimal) -> CartResponse:
    fee = DELIVERY_CHARGE if lines else Decimal("0.00")
    return CartResponse(cart_id=cart_id, items=lines, subtotal=float(subtotal),
                        delivery_charge=float(fee), total=float(subtotal + fee))


def _snapshot(lines: list[CartLine]) -> list[dict]:
    return [{"dish_id": line.dish_id, "quantity": line.quantity,
             "unit_price": f"{line.unit_price:.2f}"} for line in lines]


def _validate_current_items(db: Session, cart: Cart, profile: Profile) -> tuple[list[CartLine], Decimal]:
    lines, subtotal = _cart_lines(db, cart)
    if not lines:
        raise HTTPException(status_code=409, detail="Cart is empty")
    for line in lines:
        dish = db.get(Dish, line.dish_id)
        restaurant = db.get(Restaurant, line.restaurant_id)
        if dish is None or restaurant is None:
            raise HTTPException(status_code=409, detail="Cart contains an unavailable dish")
        if not restaurant.is_open:
            raise HTTPException(status_code=409, detail=f"Restaurant {restaurant.id} is closed")
        if not _allowed(profile, dish):
            raise HTTPException(status_code=409, detail=f"Dish {dish.id} violates profile dietary or allergen restrictions")
    return lines, subtotal


@router.post("/cart/items", response_model=CartResponse, status_code=status.HTTP_200_OK)
def add_to_cart(payload: CartItemInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dish = _orderable_dish(db, user, payload.dish_id)
    cart = _active_cart(db, user, create=True, lock=True)
    row = db.query(CartItem).filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id).with_for_update().first()
    if row is None:
        row = CartItem(cart_id=cart.id, dish_id=dish.id, quantity=payload.quantity)
        db.add(row)
    else:
        if row.quantity + payload.quantity > 99:
            raise HTTPException(status_code=422, detail="Cart quantity cannot exceed 99")
        row.quantity += payload.quantity
    cart.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    lines, subtotal = _cart_lines(db, cart)
    return _cart_totals(cart.id, lines, subtotal)


def replace_cart_item(old_dish_id: str, payload: CartItemInput, db: Session, user: User) -> CartResponse:
    """Atomically replace a cart line while applying the same ordering safeguards."""
    new_dish = _orderable_dish(db, user, payload.dish_id)
    cart = _active_cart(db, user, lock=True)
    if cart is None:
        raise HTTPException(status_code=404, detail="Active cart not found")
    old_row = db.query(CartItem).join(Cart, CartItem.cart_id == Cart.id).filter(
        Cart.user_id == user.id, Cart.status == "active", CartItem.dish_id == old_dish_id
    ).with_for_update().first()
    if old_row is None:
        raise HTTPException(status_code=404, detail="Cart item to replace was not found")
    try:
        if old_dish_id == new_dish.id:
            old_row.quantity = payload.quantity
        else:
            new_row = db.query(CartItem).filter(
                CartItem.cart_id == cart.id, CartItem.dish_id == new_dish.id
            ).with_for_update().first()
            if new_row is not None and new_row.quantity + payload.quantity > 99:
                raise HTTPException(status_code=422, detail="Cart quantity cannot exceed 99")
            if new_row is None:
                db.add(CartItem(cart_id=cart.id, dish_id=new_dish.id, quantity=payload.quantity))
            else:
                new_row.quantity += payload.quantity
            db.delete(old_row)
        cart.updated_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.rollback()
        raise
    lines, subtotal = _cart_lines(db, cart)
    return _cart_totals(cart.id, lines, subtotal)


@router.get("/cart", response_model=CartResponse)
def view_cart(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = _active_cart(db, user)
    if cart is None:
        return _cart_totals(None, [], Decimal("0.00"))
    lines, subtotal = _cart_lines(db, cart)
    return _cart_totals(cart.id, lines, subtotal)


@router.patch("/cart/items/{dish_id}", response_model=CartResponse)
def update_cart_quantity(dish_id: str, payload: QuantityInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = _active_cart(db, user, lock=True)
    if cart is None:
        raise HTTPException(status_code=404, detail="Active cart not found")
    row = db.query(CartItem).join(Cart, CartItem.cart_id == Cart.id).filter(
        Cart.user_id == user.id, Cart.status == "active", CartItem.dish_id == dish_id
    ).with_for_update().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Cart item not found")
    dish = db.get(Dish, dish_id)
    if dish is None or not _allowed(_profile(db, user), dish):
        raise HTTPException(status_code=409, detail="Dish is unavailable for this profile")
    row.quantity = payload.quantity
    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    lines, subtotal = _cart_lines(db, cart)
    return _cart_totals(cart.id, lines, subtotal)


@router.delete("/cart/items/{dish_id}", response_model=CartResponse)
def remove_cart_item(dish_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = _active_cart(db, user, lock=True)
    if cart is None:
        raise HTTPException(status_code=404, detail="Active cart not found")
    row = db.query(CartItem).join(Cart, CartItem.cart_id == Cart.id).filter(
        Cart.user_id == user.id, Cart.status == "active", CartItem.dish_id == dish_id
    ).with_for_update().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Cart item not found")
    db.delete(row)
    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    lines, subtotal = _cart_lines(db, cart)
    return _cart_totals(cart.id, lines, subtotal)


@router.post("/orders/preview", response_model=PreviewResponse)
def preview_order(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = _active_cart(db, user, lock=True)
    if cart is None:
        raise HTTPException(status_code=409, detail="Cart is empty")
    profile = _profile(db, user)
    lines, subtotal = _validate_current_items(db, cart, profile)
    fee = DELIVERY_CHARGE
    total = subtotal + fee
    expires = datetime.now(timezone.utc) + CONFIRMATION_TTL
    confirmation = OrderConfirmation(user_id=user.id, cart_id=cart.id, cart_snapshot=_snapshot(lines),
                                     total=total, expires_at=expires)
    db.add(confirmation)
    db.commit()
    return PreviewResponse(cart_id=cart.id, items=lines, subtotal=float(subtotal),
                           delivery_charge=float(fee), total=float(total), confirmation_id=confirmation.id,
                           expires_at=expires, requires_additional_confirmation=total > Decimal("2000.00"))


@router.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(payload: PlaceOrderInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    confirmation = db.query(OrderConfirmation).filter(
        OrderConfirmation.id == payload.confirmation_id,
        OrderConfirmation.user_id == user.id,
    ).with_for_update().first()
    if confirmation is None:
        raise HTTPException(status_code=400, detail="Invalid confirmation ID")
    if confirmation.consumed_at is not None:
        raise HTTPException(status_code=409, detail="Confirmation ID has already been used")
    if confirmation.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail="Confirmation ID has expired")
    cart = db.query(Cart).filter(Cart.id == confirmation.cart_id, Cart.user_id == user.id,
                                 Cart.status == "active").with_for_update().first()
    if cart is None:
        raise HTTPException(status_code=409, detail="Confirmation does not match the current cart")
    profile = _profile(db, user)
    lines, subtotal = _validate_current_items(db, cart, profile)
    if _snapshot(lines) != confirmation.cart_snapshot:
        raise HTTPException(status_code=409, detail="Cart changed after preview; preview the order again")
    fee = DELIVERY_CHARGE
    total = subtotal + fee
    if total != Decimal(confirmation.total):
        raise HTTPException(status_code=409, detail="Order total changed after preview")
    if total > Decimal("2000.00") and not payload.confirm_high_value:
        raise HTTPException(status_code=409, detail="Additional confirmation is required for orders over ₹2,000")
    try:
        order = Order(user_id=user.id, cart_id=cart.id, status="PLACED", total=total,
                      delivery_address=profile.delivery_address or {})
        db.add(order)
        db.flush()
        for line in lines:
            db.add(OrderItem(order_id=order.id, dish_id=line.dish_id,
                             quantity=line.quantity, unit_price=Decimal(str(line.unit_price))))
        confirmation.consumed_at = datetime.now(timezone.utc)
        cart.status = "ordered"
        cart.updated_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return OrderResponse(order_id=order.id, status=order.status, subtotal=float(subtotal),
                         delivery_charge=float(fee), total=float(total))


@router.get("/orders", response_model=list[OrderHistoryResponse])
def list_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    orders = db.query(Order).filter(
        Order.user_id == user.id
    ).order_by(Order.created_at.desc(), Order.id.desc()).all()
    items_by_order: dict[uuid.UUID, list[OrderHistoryItem]] = {}
    if orders:
        item_rows = db.query(OrderItem, Dish).join(
            Dish, OrderItem.dish_id == Dish.id
        ).filter(
            OrderItem.order_id.in_([order.id for order in orders])
        ).order_by(OrderItem.order_id, OrderItem.id).all()
        for item, dish in item_rows:
            items_by_order.setdefault(item.order_id, []).append(OrderHistoryItem(
                dish_id=dish.id,
                name=dish.name,
                quantity=item.quantity,
                unit_price=float(item.unit_price),
                line_total=float(item.unit_price * item.quantity),
            ))
    return [
        OrderHistoryResponse(
            order_id=order.id,
            status=order.status,
            total=float(order.total),
            created_at=order.created_at,
            updated_at=order.updated_at,
            items=items_by_order.get(order.id, []),
        )
        for order in orders
    ]


@router.get("/orders/{order_id}/track", response_model=TrackResponse)
def track_order(order_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.query(Order).filter(Order.id == order_id, Order.user_id == user.id).with_for_update().first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    current_status = order.status
    if _advance_order_status(order):
        db.commit()
    return TrackResponse(order_id=order.id, status=current_status, lifecycle=list(ORDER_STATUSES))


@router.get("/orders/{order_id}/track/stream")
async def stream_order_tracking(
    order_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = db.query(Order).filter(Order.id == order_id, Order.user_id == user.id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    initial_snapshot = _order_tracking_snapshot(db, order)
    db.commit()

    async def generate():
        current_status = initial_snapshot["status"]
        yield f"data: {json.dumps(initial_snapshot, default=str)}\n\n"

        while current_status not in {"DELIVERED", "CANCELLED"}:
            await asyncio.sleep(ORDER_TRACKING_INTERVAL_SECONDS)
            try:
                with SessionLocal() as stream_db:
                    current_order = stream_db.query(Order).filter(
                        Order.id == order_id, Order.user_id == user.id
                    ).with_for_update().first()
                    if current_order is None:
                        error = {"type": "error", "status": 404, "message": "Order not found"}
                        yield f"data: {json.dumps(error)}\n\n"
                        return
                    if _advance_order_status(current_order):
                        stream_db.commit()
                    snapshot = _order_tracking_snapshot(stream_db, current_order)
                    stream_db.commit()
            except Exception:
                logger.exception("Live order tracking stream failed")
                error = {"type": "error", "status": 500, "message": "Live order tracking is temporarily unavailable."}
                yield f"data: {json.dumps(error)}\n\n"
                return

            current_status = snapshot["status"]
            yield f"data: {json.dumps(snapshot, default=str)}\n\n"

        complete = {
            "type": "complete",
            "order_id": str(order_id),
            "status": current_status,
        }
        yield f"data: {json.dumps(complete)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/orders/{order_id}/cancel", response_model=TrackResponse)
def cancel_order(order_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.query(Order).filter(Order.id == order_id, Order.user_id == user.id).with_for_update().first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in {"PLACED", "ACCEPTED"}:
        raise HTTPException(status_code=409, detail="Order can no longer be cancelled")
    order.status = "CANCELLED"
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    return TrackResponse(order_id=order.id, status=order.status, lifecycle=list(ORDER_STATUSES))
