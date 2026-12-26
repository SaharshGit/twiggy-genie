"""Preview, place, track and cancel. The logic is in twiggy/commerce/checkout.py and orders.py."""

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from twiggy.api.deps import CurrentUser, Db
from twiggy.commerce import checkout, orders
from twiggy.commerce.checkout import PlaceResult, Preview
from twiggy.commerce.orders import FINISHED, OrderView
from twiggy.db.models import User
from twiggy.db.session import session

router = APIRouter(prefix="/orders", tags=["orders"])

LOOK_EVERY = 2  # seconds, while someone follows an order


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


@router.get("/{order_id}/live", response_class=StreamingResponse,
            responses={200: {"content": {"text/event-stream": {}}}})
async def follow(db: Db, user: CurrentUser, order_id: str) -> StreamingResponse:
    """Follow an order as it happens: a stream with an `order` event now and at each new step. It ends when the order
    is delivered or cancelled."""
    order = await orders.track_order(db, user, order_id)  # a wrong id is a normal 404, before any streaming
    return StreamingResponse(_changes(user, order), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store"})


async def _changes(user: User, order: OrderView) -> AsyncIterator[str]:
    yield _event(order)
    while order.status not in FINISHED:
        await asyncio.sleep(LOOK_EVERY)
        async with session() as db:  # a short one each time, never held open while waiting
            latest = await orders.track_order(db, user, order.order_id)
        if latest.status != order.status:
            yield _event(latest)
        order = latest


def _event(order: OrderView) -> str:
    return f"event: order\ndata: {order.model_dump_json()}\n\n"


@router.post("/{order_id}/cancel")
async def cancel(db: Db, user: CurrentUser, order_id: str) -> OrderView:
    """Possible until the kitchen starts preparing it, 2 minutes after it's placed."""
    return await orders.cancel_order(db, user, order_id)
