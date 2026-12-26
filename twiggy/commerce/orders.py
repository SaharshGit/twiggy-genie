"""Placed orders: track, cancel, list.

There's no real kitchen, so progress is simulated from the clock: an order's status depends only on how long ago it
was placed. Nothing runs in the background and nothing can get stuck or lost when the app restarts. It moves faster
than real life, so that a whole order can be watched in 5 minutes.
"""

import uuid
from datetime import datetime, timedelta, timezone
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from twiggy.db.models import Order, User
from twiggy.errors import NotAllowed, NotFound


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


# When each step is reached, counted from the moment the order was placed.
TIMELINE = [
    (OrderStatus.PLACED, timedelta(0)),
    (OrderStatus.ACCEPTED, timedelta(seconds=30)),
    (OrderStatus.PREPARING, timedelta(minutes=2)),
    (OrderStatus.OUT_FOR_DELIVERY, timedelta(minutes=3)),
    (OrderStatus.DELIVERED, timedelta(minutes=5)),
]
CAN_CANCEL = {OrderStatus.PLACED, OrderStatus.ACCEPTED}  # until the kitchen starts cooking
FINISHED = {OrderStatus.DELIVERED, OrderStatus.CANCELLED}  # nothing changes after these

MESSAGES = {
    OrderStatus.PLACED: "Waiting for the restaurant to accept your order.",
    OrderStatus.ACCEPTED: "The restaurant has accepted your order.",
    OrderStatus.PREPARING: "The kitchen is preparing your food.",
    OrderStatus.OUT_FOR_DELIVERY: "Your food is on its way.",
    OrderStatus.DELIVERED: "Your order has been delivered.",
    OrderStatus.CANCELLED: "This order was cancelled.",
}


class Step(BaseModel):
    status: OrderStatus
    at: datetime


class OrderLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderView(BaseModel):
    order_id: str
    status: OrderStatus
    message: str
    can_cancel: bool
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLine]
    total: int
    address: str
    eta_minutes: int  # the estimate given when ordering; the demo moves faster than this
    placed_at: datetime
    history: list[Step]  # the steps reached so far, oldest first


def history(placed_at: datetime, cancelled_at: datetime | None, now: datetime) -> list[Step]:
    """The steps reached so far. The last one is the current status."""
    until = cancelled_at or now
    steps = [Step(status=status, at=placed_at + after) for status, after in TIMELINE if placed_at + after <= until]
    if cancelled_at:
        steps.append(Step(status=OrderStatus.CANCELLED, at=cancelled_at))
    return steps


def describe(order: Order) -> OrderView:
    # An order is always at least PLACED, even if two servers' clocks differ by a moment.
    now = max(datetime.now(timezone.utc), order.placed_at)
    steps = history(order.placed_at, order.cancelled_at, now)
    status = steps[-1].status
    lines = [OrderLine(dish_id=item.dish_id, name=item.name, quantity=item.quantity, unit_price=item.unit_price,
                       line_total=item.unit_price * item.quantity)
             for item in sorted(order.items, key=lambda item: item.dish_id)]
    return OrderView(order_id=str(order.id), status=status, message=MESSAGES[status], can_cancel=status in CAN_CANCEL,
                     restaurant_id=order.restaurant_id, restaurant_name=order.restaurant.name, items=lines,
                     total=order.total, address=order.address, eta_minutes=order.eta_minutes,
                     placed_at=order.placed_at, history=steps)


def _orders_of(user: User):
    return select(Order).where(Order.user_id == user.id).options(
        selectinload(Order.items), joinedload(Order.restaurant, innerjoin=True))


async def _find(db: AsyncSession, user: User, order_id: str, lock: bool = False) -> Order:
    """Someone else's order gets the same answer as one that doesn't exist."""
    not_found = NotFound(f"You have no order with id {order_id}.")
    try:
        query = _orders_of(user).where(Order.id == uuid.UUID(order_id))
    except ValueError:
        raise not_found from None
    if lock:
        query = query.with_for_update(of=Order).execution_options(populate_existing=True)
    order = await db.scalar(query)
    if order is None:
        raise not_found
    return order


async def track_order(db: AsyncSession, user: User, order_id: str | None = None) -> OrderView:
    """Without an id: the user's latest order, for "where's my food?"."""
    if order_id:
        return describe(await _find(db, user, order_id))
    latest = await db.scalar(_orders_of(user).order_by(Order.placed_at.desc()).limit(1))
    if latest is None:
        raise NotFound("You haven't ordered anything yet.")
    return describe(latest)


async def list_orders(db: AsyncSession, user: User, limit: int = 10) -> list[OrderView]:
    """Newest first."""
    return [describe(order) for order in await db.scalars(
        _orders_of(user).order_by(Order.placed_at.desc()).limit(limit))]


async def cancel_order(db: AsyncSession, user: User, order_id: str) -> OrderView:
    """Allowed until the kitchen starts. Cancelling twice is harmless."""
    order = await _find(db, user, order_id, lock=True)
    current = describe(order)
    if current.status == OrderStatus.CANCELLED:
        return current
    if not current.can_cancel:
        raise NotAllowed(f"It's too late to cancel. {current.message}")
    order.cancelled_at = datetime.now(timezone.utc)
    await db.flush()
    return describe(order)
