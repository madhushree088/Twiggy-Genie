"""Authenticated group ordering over the shared restaurant and order catalog."""
import hashlib
import secrets
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from src.auth import get_current_user
from src.commerce import DELIVERY_CHARGE, _allowed, _orderable_dish, _profile
from src.db import get_db
from src.models import (
    Cart, CartItem, Dish, GroupOrder, GroupOrderItem, GroupOrderParticipant,
    Order, OrderItem, Profile, Restaurant, User,
)

router = APIRouter(prefix="/api/groups", tags=["group ordering"])
INVITATION_TOKEN_BYTES = 32
MAX_GROUP_PARTICIPANTS = 20


class CreateGroupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JoinGroupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invitation_token: str = Field(min_length=40, max_length=100)


class GroupItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=1, le=99)


class GroupQuantityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(ge=1, le=99)


class GroupItemOutput(BaseModel):
    item_id: uuid.UUID
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    user_id: uuid.UUID
    user_name: str
    quantity: int
    unit_price: float
    line_total: float
    available: bool
    availability_issue: str | None


class GroupParticipantOutput(BaseModel):
    user_id: uuid.UUID
    name: str
    is_host: bool
    subtotal: float


class GroupOrderOutput(BaseModel):
    group_id: uuid.UUID
    status: str
    host_user_id: uuid.UUID
    participants: list[GroupParticipantOutput]
    items: list[GroupItemOutput]
    subtotal: float
    delivery_charge: float
    total: float
    submitted_order_id: uuid.UUID | None


class GroupCreatedOutput(GroupOrderOutput):
    invitation_token: str


class GroupSubmittedOutput(BaseModel):
    group_id: uuid.UUID
    status: str
    order_id: uuid.UUID
    subtotal: float
    delivery_charge: float
    total: float


class GroupSubmitInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm_high_value: bool = False


def _invitation_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _display_name(user: User) -> str:
    """Expose a first-name label in the shared cart, never account details."""
    return (user.full_name or "Guest").strip().split(maxsplit=1)[0]


def _load_group(db: Session, group_id: uuid.UUID, *, lock: bool = False) -> GroupOrder:
    query = db.query(GroupOrder).filter(GroupOrder.id == group_id)
    if lock:
        query = query.with_for_update()
    group = query.first()
    if group is None:
        raise HTTPException(status_code=404, detail="Group order not found")
    return group


def _require_member(db: Session, group: GroupOrder, user: User) -> GroupOrderParticipant:
    member = db.get(GroupOrderParticipant, (group.id, user.id))
    if member is None:
        raise HTTPException(status_code=403, detail="Join this group order before viewing or changing it")
    return member


def _group_snapshot(db: Session, group: GroupOrder) -> GroupOrderOutput:
    participants = db.query(GroupOrderParticipant, User).join(
        User, GroupOrderParticipant.user_id == User.id
    ).filter(GroupOrderParticipant.group_id == group.id).order_by(
        GroupOrderParticipant.joined_at, User.id
    ).all()
    item_rows = db.query(GroupOrderItem, Dish, Restaurant, User).join(
        Dish, GroupOrderItem.dish_id == Dish.id
    ).join(Restaurant, Dish.restaurant_id == Restaurant.id).join(
        User, GroupOrderItem.user_id == User.id
    ).filter(GroupOrderItem.group_id == group.id).order_by(
        User.id, Dish.id, GroupOrderItem.id
    ).all()
    subtotals = {participant.user_id: Decimal("0.00") for participant, _ in participants}
    items = []
    subtotal = Decimal("0.00")
    for item, dish, restaurant, user in item_rows:
        price = Decimal(dish.price)
        line_total = price * item.quantity
        subtotal += line_total
        subtotals[user.id] = subtotals.get(user.id, Decimal("0.00")) + line_total
        profile = db.get(Profile, user.id)
        issue = None
        if not restaurant.is_open:
            issue = "restaurant_closed"
        elif profile is None:
            issue = "profile_missing"
        elif not _allowed(profile, dish):
            issue = "diet_or_allergen_restriction"
        items.append(GroupItemOutput(
            item_id=item.id, dish_id=dish.id, dish_name=dish.name,
            restaurant_id=restaurant.id, restaurant_name=restaurant.name,
            user_id=user.id, user_name=_display_name(user), quantity=item.quantity,
            unit_price=float(price), line_total=float(line_total),
            available=issue is None, availability_issue=issue,
        ))
    subtotal = subtotal.quantize(Decimal("0.01"))
    fee = DELIVERY_CHARGE if items else Decimal("0.00")
    return GroupOrderOutput(
        group_id=group.id, status=group.status, host_user_id=group.host_user_id,
        participants=[GroupParticipantOutput(
            user_id=participant.user_id, name=_display_name(user),
            is_host=participant.user_id == group.host_user_id,
            subtotal=float(subtotals.get(participant.user_id, Decimal("0.00")).quantize(Decimal("0.01"))),
        ) for participant, user in participants],
        items=items, subtotal=float(subtotal), delivery_charge=float(fee),
        total=float(subtotal + fee), submitted_order_id=group.submitted_order_id,
    )


@router.post("", response_model=GroupCreatedOutput, status_code=status.HTTP_201_CREATED)
def create_group_order(
    _payload: CreateGroupInput, db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    _profile(db, user)
    raw_token = secrets.token_urlsafe(INVITATION_TOKEN_BYTES)
    group = GroupOrder(
        host_user_id=user.id, invitation_token_hash=_invitation_hash(raw_token), status="open",
    )
    db.add(group)
    db.flush()
    db.add(GroupOrderParticipant(group_id=group.id, user_id=user.id))
    db.commit()
    return GroupCreatedOutput(**_group_snapshot(db, group).model_dump(), invitation_token=raw_token)


@router.get("", response_model=list[GroupOrderOutput])
def list_group_orders(
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    groups = db.query(GroupOrder).join(
        GroupOrderParticipant, GroupOrderParticipant.group_id == GroupOrder.id
    ).filter(GroupOrderParticipant.user_id == user.id).order_by(
        GroupOrder.created_at.desc(), GroupOrder.id.desc()
    ).all()
    return [_group_snapshot(db, group) for group in groups]


@router.post("/join", response_model=GroupOrderOutput)
def join_group_order(
    payload: JoinGroupInput, db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    _profile(db, user)
    group = db.query(GroupOrder).filter(
        GroupOrder.invitation_token_hash == _invitation_hash(payload.invitation_token)
    ).with_for_update().first()
    if group is None:
        raise HTTPException(status_code=404, detail="Invitation link is invalid")
    if group.status != "open":
        raise HTTPException(status_code=409, detail="This group order is no longer open")
    if db.get(GroupOrderParticipant, (group.id, user.id)) is None:
        count = db.query(GroupOrderParticipant).filter(GroupOrderParticipant.group_id == group.id).count()
        if count >= MAX_GROUP_PARTICIPANTS:
            raise HTTPException(status_code=409, detail="This group order has reached its participant limit")
        db.add(GroupOrderParticipant(group_id=group.id, user_id=user.id))
        db.commit()
    return _group_snapshot(db, group)


@router.get("/{group_id}", response_model=GroupOrderOutput)
def get_group_order(
    group_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    group = _load_group(db, group_id)
    _require_member(db, group, user)
    return _group_snapshot(db, group)


@router.post("/{group_id}/items", response_model=GroupOrderOutput)
def add_group_item(
    group_id: uuid.UUID, payload: GroupItemInput,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    group = _load_group(db, group_id, lock=True)
    _require_member(db, group, user)
    if group.status != "open":
        raise HTTPException(status_code=409, detail="Only open group orders can be changed")
    dish = _orderable_dish(db, user, payload.dish_id)
    row = db.query(GroupOrderItem).filter(
        GroupOrderItem.group_id == group.id,
        GroupOrderItem.user_id == user.id,
        GroupOrderItem.dish_id == dish.id,
    ).with_for_update().first()
    if row is None:
        db.add(GroupOrderItem(group_id=group.id, user_id=user.id, dish_id=dish.id, quantity=payload.quantity))
    else:
        if row.quantity + payload.quantity > 99:
            raise HTTPException(status_code=422, detail="Your group item quantity cannot exceed 99")
        row.quantity += payload.quantity
    db.commit()
    return _group_snapshot(db, group)


@router.patch("/{group_id}/items/{item_id}", response_model=GroupOrderOutput)
def update_group_item(
    group_id: uuid.UUID, item_id: uuid.UUID, payload: GroupQuantityInput,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    group = _load_group(db, group_id, lock=True)
    _require_member(db, group, user)
    if group.status != "open":
        raise HTTPException(status_code=409, detail="Only open group orders can be changed")
    item = db.query(GroupOrderItem).filter(
        GroupOrderItem.id == item_id, GroupOrderItem.group_id == group.id,
        GroupOrderItem.user_id == user.id,
    ).with_for_update().first()
    if item is None:
        raise HTTPException(status_code=404, detail="Your group item was not found")
    _orderable_dish(db, user, item.dish_id)
    item.quantity = payload.quantity
    db.commit()
    return _group_snapshot(db, group)


@router.delete("/{group_id}/items/{item_id}", response_model=GroupOrderOutput)
def remove_group_item(
    group_id: uuid.UUID, item_id: uuid.UUID,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    group = _load_group(db, group_id, lock=True)
    _require_member(db, group, user)
    if group.status != "open":
        raise HTTPException(status_code=409, detail="Only open group orders can be changed")
    item = db.query(GroupOrderItem).filter(
        GroupOrderItem.id == item_id, GroupOrderItem.group_id == group.id,
        GroupOrderItem.user_id == user.id,
    ).with_for_update().first()
    if item is None:
        raise HTTPException(status_code=404, detail="Your group item was not found")
    db.delete(item)
    db.commit()
    return _group_snapshot(db, group)


@router.post("/{group_id}/submit", response_model=GroupSubmittedOutput, status_code=status.HTTP_201_CREATED)
def submit_group_order(
    group_id: uuid.UUID, payload: GroupSubmitInput,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    group = _load_group(db, group_id, lock=True)
    _require_member(db, group, user)
    if group.host_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the group host can submit this order")
    if group.status != "open":
        raise HTTPException(status_code=409, detail="This group order is no longer open")
    group_rows = db.query(GroupOrderItem).filter(
        GroupOrderItem.group_id == group.id
    ).order_by(GroupOrderItem.user_id, GroupOrderItem.dish_id).with_for_update().all()
    if not group_rows:
        raise HTTPException(status_code=409, detail="Add at least one dish before submitting the group order")
    lines: list[tuple[GroupOrderItem, Dish]] = []
    subtotal = Decimal("0.00")
    for item in group_rows:
        participant = db.get(User, item.user_id)
        if participant is None:
            raise HTTPException(status_code=409, detail="A participant account is unavailable")
        dish = _orderable_dish(db, participant, item.dish_id)
        lines.append((item, dish))
        subtotal += Decimal(dish.price) * item.quantity
    subtotal = subtotal.quantize(Decimal("0.01"))
    fee = DELIVERY_CHARGE
    total = subtotal + fee
    if total > Decimal("2000.00") and not payload.confirm_high_value:
        raise HTTPException(status_code=409, detail="This group order is over ₹2,000. Confirm the total to submit it.")

    host_profile = _profile(db, user)
    try:
        cart = Cart(user_id=user.id, status="ordered")
        db.add(cart)
        db.flush()
        order = Order(
            user_id=user.id, cart_id=cart.id, status="PLACED", total=total,
            delivery_address=host_profile.delivery_address or {},
        )
        db.add(order)
        db.flush()
        totals_by_dish: dict[str, int] = {}
        for item, dish in lines:
            totals_by_dish[dish.id] = totals_by_dish.get(dish.id, 0) + item.quantity
            db.add(OrderItem(
                order_id=order.id, dish_id=dish.id, quantity=item.quantity,
                unit_price=Decimal(dish.price),
            ))
        for dish_id, quantity in totals_by_dish.items():
            db.add(CartItem(cart_id=cart.id, dish_id=dish_id, quantity=quantity))
        group.status = "submitted"
        group.submitted_order_id = order.id
        db.commit()
    except Exception:
        db.rollback()
        raise
    return GroupSubmittedOutput(
        group_id=group.id, status=group.status, order_id=order.id,
        subtotal=float(subtotal), delivery_charge=float(fee), total=float(total),
    )


@router.post("/{group_id}/cancel", response_model=GroupOrderOutput)
def cancel_group_order(
    group_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    group = _load_group(db, group_id, lock=True)
    _require_member(db, group, user)
    if group.host_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the group host can cancel this order")
    if group.status != "open":
        raise HTTPException(status_code=409, detail="Only open group orders can be cancelled")
    group.status = "cancelled"
    db.commit()
    return _group_snapshot(db, group)
