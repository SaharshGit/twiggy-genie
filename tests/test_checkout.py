import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from twiggy.commerce import cart, checkout
from twiggy.db.models import Confirmation, Diet, Dish, Order, OrderItem, Restaurant, User
from twiggy.errors import NotAllowed

PANI_PURI = "D2707"  # ₹92, from R109 in Bengaluru
DABELI = "D2711"  # ₹92, contains peanut, also from R109


@pytest.fixture
def shop(client, new_user):
    """A user with a cart, and short names for the calls."""

    class Shop:
        async def start(self, quantity=1, dish=PANI_PURI, **profile):
            self.me = await new_user(**profile)
            await self.add(quantity, dish)
            return self

        async def add(self, quantity=1, dish=PANI_PURI):
            body = {"dish_id": dish, "quantity": quantity}
            assert (await client.post("/api/cart/items", json=body, headers=self.me)).status_code == 200

        async def preview(self):
            return await client.post("/api/orders/preview", headers=self.me)

        async def preview_id(self) -> str:
            return (await self.preview()).json()["confirmation_id"]

        async def place(self, confirmation_id, headers=None):
            return await client.post("/api/orders", json={"confirmation_id": confirmation_id},
                                     headers=headers or self.me)

        async def cart(self):
            return (await client.get("/api/cart", headers=self.me)).json()

        async def update_profile(self, **changes):
            assert (await client.patch("/api/profile", json=changes, headers=self.me)).status_code == 200

    return Shop()


async def orders(db) -> int:
    return await db.scalar(select(func.count()).select_from(Order))


async def refused(db, response, because: str):
    assert response.status_code == 409, response.text
    assert because in response.json()["detail"]
    assert await orders(db) == 0


async def test_preview_then_place(db, shop):
    await shop.start(2, budget=500)
    preview = (await shop.preview()).json()
    assert (preview["total"], preview["eta_minutes"], preview["warnings"]) == (184, 22, [])
    assert preview["address"] == "12, MG Road, Bengaluru"
    assert "Twiggy profile" in preview["address_note"]
    assert await orders(db) == 0  # a preview orders nothing

    placed = (await shop.place(preview["confirmation_id"])).json()
    assert placed["status"] == "placed"
    assert placed["order"]["total"] == 184
    order = await db.scalar(select(Order))
    assert (str(order.id), order.total, order.address) == (placed["order"]["order_id"], 184, "12, MG Road, Bengaluru")
    item = await db.scalar(select(OrderItem))
    assert (item.dish_id, item.unit_price, item.quantity) == (PANI_PURI, 92, 2)
    assert (await shop.cart())["items"] == []


@pytest.mark.parametrize("made_up", ["", "yes", "cf_made_up", "confirmed", "' OR 1=1 --"])
async def test_a_made_up_id_is_refused(db, shop, made_up):
    await shop.start()
    await shop.preview()
    await refused(db, await shop.place(made_up), "isn't valid")


async def test_an_id_is_required(client, shop):
    await shop.start()
    assert (await client.post("/api/orders", json={}, headers=shop.me)).status_code == 422


async def test_someone_elses_id_is_refused(db, shop, client, new_user):
    await shop.start()
    confirmation_id = await shop.preview_id()
    thief = await new_user()
    await client.post("/api/cart/items", json={"dish_id": PANI_PURI}, headers=thief)  # the very same cart
    await refused(db, await shop.place(confirmation_id, headers=thief), "isn't valid")


async def test_an_id_works_only_once(db, shop):
    await shop.start()
    confirmation_id = await shop.preview_id()
    await shop.place(confirmation_id)
    await shop.add()  # the same cart again
    again = await shop.place(confirmation_id)
    assert again.status_code == 409 and "already been used" in again.json()["detail"]
    assert await orders(db) == 1


async def test_an_expired_id_is_refused(db, shop):
    await shop.start()
    preview = (await shop.preview()).json()
    lifetime = datetime.fromisoformat(preview["expires_at"]) - datetime.now(timezone.utc)
    assert timedelta(minutes=9) < lifetime <= timedelta(minutes=10)
    await db.execute(update(Confirmation).values(expires_at=datetime.now(timezone.utc)))
    await refused(db, await shop.place(preview["confirmation_id"]), "expired")


async def test_only_the_newest_preview_counts(db, shop):
    await shop.start()
    old, new = await shop.preview_id(), await shop.preview_id()
    await refused(db, await shop.place(old), "newer preview")
    assert (await shop.place(new)).json()["status"] == "placed"


async def test_changing_the_cart_after_the_preview(db, shop):
    await shop.start()
    confirmation_id = await shop.preview_id()
    await shop.add()
    await refused(db, await shop.place(confirmation_id), "changed since the preview")


async def test_changing_the_address_after_the_preview(db, shop):
    await shop.start()
    confirmation_id = await shop.preview_id()
    await shop.update_profile(address="221B Baker Street")
    await refused(db, await shop.place(confirmation_id), "changed since the preview")


async def test_a_price_change_after_the_preview(db, shop):
    await shop.start()
    confirmation_id = await shop.preview_id()
    await db.execute(update(Dish).where(Dish.id == PANI_PURI).values(price=500))
    await refused(db, await shop.place(confirmation_id), "changed since the preview")


async def test_an_allergy_saved_after_the_preview(db, shop):
    await shop.start(dish=DABELI)
    confirmation_id = await shop.preview_id()
    await shop.update_profile(allergens=["peanut"])
    await refused(db, await shop.place(confirmation_id), "contains peanut")
    await refused(db, await shop.preview(), "contains peanut")


async def test_the_restaurant_closing_after_the_preview(db, shop):
    await shop.start()
    confirmation_id = await shop.preview_id()
    await db.execute(update(Restaurant).where(Restaurant.id == "R109").values(is_open=False))
    db.expire_all()
    await refused(db, await shop.place(confirmation_id), "restaurant is closed")


async def test_above_2000_asks_twice(db, shop):
    await shop.start(22)  # ₹2,024
    preview = (await shop.preview()).json()
    assert preview["needs_second_yes"] is True
    first = (await shop.place(preview["confirmation_id"])).json()
    assert first["status"] == "confirm_again" and first["order"] is None
    assert await orders(db) == 0
    assert (await shop.cart())["total"] == 2024  # the cart is still there
    await refused(db, await shop.place(preview["confirmation_id"]), "already been used")  # repeating the first id
    second = (await shop.place(first["confirmation_id"])).json()
    assert second["status"] == "placed"
    assert await orders(db) == 1


async def test_changing_the_cart_between_the_two_yeses(db, shop):
    await shop.start(22)
    second_id = (await shop.place(await shop.preview_id())).json()["confirmation_id"]
    await shop.add(10)
    await refused(db, await shop.place(second_id), "changed since the preview")


async def test_exactly_2000_asks_once(db, shop):
    await db.execute(update(Dish).where(Dish.id == PANI_PURI).values(price=2000))
    await shop.start()
    assert (await shop.place(await shop.preview_id())).json()["status"] == "placed"


async def test_over_budget_warns_but_does_not_block(shop):
    await shop.start(6, budget=500)  # ₹552
    preview = (await shop.preview()).json()
    assert preview["warnings"] == ["This is ₹52 over your usual budget of ₹500."]
    assert (await shop.place(preview["confirmation_id"])).json()["status"] == "placed"


async def test_an_empty_cart_or_missing_address(client, db, shop, new_user):
    empty = await client.post("/api/orders/preview", headers=await new_user())
    await refused(db, empty, "cart is empty")
    await shop.start()
    await db.execute(update(User).values(address=None))
    db.expire_all()
    await refused(db, await shop.preview(), "delivery address")


async def test_placing_twice_at_the_same_moment_makes_one_order(database_url):
    """Uses separate, real connections, because the usual test session can't do two things at once."""
    engine = create_async_engine(database_url)
    user = User(diet=Diet.NONVEG, allergens=[], city="Bengaluru", address="Test address", is_eval=True)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session, session.begin():
            session.add(user)
            await session.flush()
            await cart.add_to_cart(session, user, PANI_PURI)
            confirmation_id = (await checkout.preview_order(session, user)).confirmation_id

        async def place():
            async with AsyncSession(engine) as session, session.begin():
                return (await checkout.place_order(session, user, confirmation_id)).status

        results = await asyncio.gather(*(place() for _ in range(5)), return_exceptions=True)
        assert results.count("placed") == 1
        assert sum(isinstance(r, NotAllowed) for r in results) == 4
        async with AsyncSession(engine) as session:
            count = select(func.count()).select_from(Order).where(Order.user_id == user.id)
            assert await session.scalar(count) == 1
    finally:
        async with AsyncSession(engine) as session, session.begin():
            await session.execute(delete(User).where(User.id == user.id))
        await engine.dispose()
