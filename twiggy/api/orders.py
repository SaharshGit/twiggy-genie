"""Preview, place, track and cancel. The logic is in twiggy/commerce/checkout.py and orders.py."""

from fastapi import APIRouter
from pydantic import BaseModel

from twiggy.api.deps import CurrentUser, Db
from twiggy.commerce import checkout, orders
from twiggy.commerce.checkout import PlaceResult, Preview
from twiggy.commerce.orders import OrderView

router = APIRouter(prefix="/orders", tags=["orders"])


class PlaceOrder(BaseModel):
    confirmation_id: str


@router.post("/preview")
async def preview(db: Db, user: CurrentUser) -> Preview:
    """See exactly what would be ordered, and get a confirmation id. Nothing is ordered."""
    return await checkout.preview_order(db, user)


@router.post("")
async def place(db: Db, user: CurrentUser, body: PlaceOrder) -> PlaceResult:
    """Order what was previewed. Above ₹2,000, the first call returns a second id instead of ordering."""
    return await checkout.place_order(db, user, body.confirmation_id)


@router.get("")
async def recent(db: Db, user: CurrentUser) -> list[OrderView]:
    """Your last 10 orders, newest first."""
    return await orders.list_orders(db, user)


@router.get("/{order_id}")
async def track(db: Db, user: CurrentUser, order_id: str) -> OrderView:
    """Where is it? The demo runs fast: an order is delivered 5 minutes after it's placed."""
    return await orders.track_order(db, user, order_id)


@router.post("/{order_id}/cancel")
async def cancel(db: Db, user: CurrentUser, order_id: str) -> OrderView:
    """Possible until the kitchen starts preparing it, 2 minutes after it's placed."""
    return await orders.cancel_order(db, user, order_id)
