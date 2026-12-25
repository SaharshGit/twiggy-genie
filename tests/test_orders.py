import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

from twiggy.commerce.orders import track_order
from twiggy.db.models import Dish, Order, User
from twiggy.errors import NotFound

PANI_PURI = "D2707"  # ₹92, from R109 in Bengaluru


@pytest.fixture
def order(client):
    async def place(me, quantity=1) -> dict:
        await client.post("/api/cart/items", json={"dish_id": PANI_PURI, "quantity": quantity}, headers=me)
        preview = (await client.post("/api/orders/preview", headers=me)).json()
        body = {"confirmation_id": preview["confirmation_id"]}
        return (await client.post("/api/orders", json=body, headers=me)).json()["order"]

    return place


@pytest.fixture
def pretend_placed(db):
    """Moves an order's start into the past, instead of making the test wait."""

    async def move(order_id, **ago):
        placed_at = datetime.now(timezone.utc) - timedelta(**ago)
        await db.execute(update(Order).where(Order.id == uuid.UUID(order_id)).values(placed_at=placed_at))
        db.expire_all()

    return move


async def track(client, me, order_id):
    return await client.get(f"/api/orders/{order_id}", headers=me)


async def cancel(client, me, order_id):
    return await client.post(f"/api/orders/{order_id}/cancel", headers=me)


STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


@pytest.mark.parametrize("seconds, reached, can_cancel", [
    (0, 1, True), (25, 1, True), (31, 2, True), (115, 2, True), (121, 3, False), (181, 4, False), (301, 5, False),
    (90 * 24 * 3600, 5, False),
])
async def test_an_order_moves_through_every_step(client, new_user, order, pretend_placed, seconds, reached, can_cancel):
    me = await new_user()
    placed = await order(me, 2)
    await pretend_placed(placed["order_id"], seconds=seconds)
    now = (await track(client, me, placed["order_id"])).json()
    assert [step["status"] for step in now["history"]] == STEPS[:reached]
    assert now["status"] == STEPS[reached - 1]
    assert now["can_cancel"] == can_cancel
    assert (now["total"], now["items"][0]["quantity"], now["restaurant_id"]) == (184, 2, "R109")
    assert (await cancel(client, me, placed["order_id"])).status_code == (200 if can_cancel else 409)


async def test_a_cancelled_order_stays_cancelled(client, new_user, order, pretend_placed):
    me = await new_user()
    order_id = (await order(me))["order_id"]
    first = (await cancel(client, me, order_id)).json()
    assert first["status"] == "CANCELLED" and first["can_cancel"] is False
    assert [step["status"] for step in first["history"]] == ["PLACED", "CANCELLED"]
    assert (await cancel(client, me, order_id)).json()["status"] == "CANCELLED"  # asking twice is harmless
    await pretend_placed(order_id, minutes=10)
    assert (await track(client, me, order_id)).json()["status"] == "CANCELLED"


async def test_too_late_to_cancel_says_why(client, new_user, order, pretend_placed):
    me = await new_user()
    order_id = (await order(me))["order_id"]
    await pretend_placed(order_id, minutes=4)
    refused = await cancel(client, me, order_id)
    assert refused.json()["detail"] == "It's too late to cancel. Your food is on its way."
    assert (await track(client, me, order_id)).json()["status"] == "OUT_FOR_DELIVERY"


async def test_orders_are_private(client, new_user, order):
    owner, other = await new_user(), await new_user()
    order_id = (await order(owner))["order_id"]
    assert (await track(client, other, order_id)).status_code == 404
    assert (await cancel(client, other, order_id)).status_code == 404
    assert (await client.get("/api/orders", headers=other)).json() == []
    assert (await track(client, owner, order_id)).json()["status"] == "PLACED"
    assert (await client.get("/api/orders")).status_code == 401


@pytest.mark.parametrize("wrong", ["1", "latest", str(uuid.uuid4())])
async def test_unknown_orders(client, new_user, wrong):
    me = await new_user()
    assert (await track(client, me, wrong)).status_code == 404
    assert (await cancel(client, me, wrong)).status_code == 404


async def test_the_list_and_the_latest_order(client, db, new_user, order, pretend_placed):
    me = await new_user(budget=777)
    user = await db.scalar(User.__table__.select().where(User.budget == 777).with_only_columns(User.id))
    user = await db.get(User, user)
    with pytest.raises(NotFound, match="haven't ordered"):
        await track_order(db, user)
    old = (await order(me))["order_id"]
    await pretend_placed(old, hours=1)
    new = (await order(me, 3))["order_id"]
    assert [o["order_id"] for o in (await client.get("/api/orders", headers=me)).json()] == [new, old]
    user = await db.get(User, user.id)
    assert (await track_order(db, user)).order_id == new


async def test_old_orders_keep_their_prices(client, db, new_user, order):
    me = await new_user()
    order_id = (await order(me))["order_id"]
    await db.execute(update(Dish).where(Dish.id == PANI_PURI).values(price=999, name="New name"))
    db.expire_all()
    line = (await track(client, me, order_id)).json()["items"][0]
    assert (line["unit_price"], line["name"]) == (92, "Pani Puri (Regular)")
