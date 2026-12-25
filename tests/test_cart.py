import asyncio
import json

import pytest
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from twiggy.commerce import cart
from twiggy.db.models import Diet, Restaurant, User
from twiggy.db.seed import DATASET

RESTAURANTS = {r["id"]: r for r in json.loads((DATASET / "restaurants.json").read_text(encoding="utf-8"))}
DISHES = {d["id"]: d for d in json.loads((DATASET / "dishes.json").read_text(encoding="utf-8"))}

# All from R109 in Bengaluru, except where noted.
PANI_PURI = "D2707"  # veg, gluten, ₹92
DABELI = "D2711"  # veg, contains peanut
OTHER_RESTAURANT = "D0001"  # veg, no allergens, from R001 in Bengaluru


async def add(client, me, dish_id, quantity=1):
    return await client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": quantity}, headers=me)


async def change(client, me, dish_id, quantity):
    return await client.patch(f"/api/cart/items/{dish_id}", json={"quantity": quantity}, headers=me)


async def view(client, me) -> dict:
    return (await client.get("/api/cart", headers=me)).json()


def contents(cart_view) -> dict[str, int]:
    return {item["dish_id"]: item["quantity"] for item in cart_view["items"]}


async def test_add_change_remove(client, new_user):
    me = await new_user()
    assert (await view(client, me))["items"] == []
    await add(client, me, PANI_PURI)
    added = (await add(client, me, PANI_PURI, 2)).json()
    assert contents(added) == {PANI_PURI: 3}
    assert added["total"] == 3 * DISHES[PANI_PURI]["price"]
    await add(client, me, DABELI)
    assert contents((await change(client, me, PANI_PURI, 2)).json()) == {PANI_PURI: 2, DABELI: 1}
    saved = await view(client, me)
    assert saved["total"] == 2 * DISHES[PANI_PURI]["price"] + DISHES[DABELI]["price"]
    assert saved["restaurant_id"] == "R109"
    assert contents((await change(client, me, PANI_PURI, 0)).json()) == {DABELI: 1}
    assert (await client.delete("/api/cart", headers=me)).json()["items"] == []
    assert (await view(client, me))["total"] == 0


async def test_delivery_time_follows_the_slowest_dish(client, new_user):
    me = await new_user()
    menu = (await client.get("/api/restaurants/R109/menu", headers=me)).json()["dishes"]
    fast, slow = min(menu, key=lambda d: d["eta_minutes"]), max(menu, key=lambda d: d["eta_minutes"])
    assert (await add(client, me, fast["id"])).json()["eta_minutes"] == fast["eta_minutes"]
    assert (await add(client, me, slow["id"])).json()["eta_minutes"] == slow["eta_minutes"]


@pytest.mark.parametrize("profile, dish_id, reason", [
    ({"allergens": ["peanut"]}, DABELI, "contains peanut, which you're allergic to"),
    ({"diet": "veg"}, "D0002", "contains meat or seafood, which isn't in your veg diet"),
    ({"diet": "jain"}, OTHER_RESTAURANT, "isn't Jain-friendly"),
    ({"city": "Pune"}, OTHER_RESTAURANT, "doesn't deliver to Pune"),
    ({}, next(d["id"] for d in DISHES.values() if d["restaurant_id"] == "R013"), "the restaurant is closed"),
])
async def test_blocked_dishes_never_get_in(client, new_user, profile, dish_id, reason):
    me = await new_user(**profile)
    response = await add(client, me, dish_id)
    assert response.status_code == 409
    assert reason in response.json()["detail"]
    assert (await view(client, me))["items"] == []


async def test_no_blocked_dish_of_a_whole_menu_gets_in(client, new_user):
    me = await new_user(diet="veg", allergens=["peanut"])
    for dish in (await client.get("/api/restaurants/R109/menu", headers=me)).json()["dishes"]:
        assert ((await add(client, me, dish["id"])).status_code == 200) == dish["allowed"]


async def test_one_restaurant_at_a_time(client, new_user):
    me = await new_user()
    await add(client, me, PANI_PURI)
    refused = await add(client, me, OTHER_RESTAURANT)
    assert refused.status_code == 409
    assert "one restaurant" in refused.json()["detail"]
    assert contents(await view(client, me)) == {PANI_PURI: 1}  # never emptied silently
    await client.delete("/api/cart", headers=me)
    assert (await add(client, me, OTHER_RESTAURANT)).status_code == 200


async def test_carts_are_private(client, new_user):
    one, two = await new_user(), await new_user()
    await add(client, one, PANI_PURI)
    assert (await view(client, two))["items"] == []
    assert (await change(client, two, PANI_PURI, 0)).status_code == 404
    await client.delete("/api/cart", headers=two)
    assert contents(await view(client, one)) == {PANI_PURI: 1}
    assert (await client.get("/api/cart")).status_code == 401


async def test_quantity_limits(client, new_user):
    me = await new_user()
    for bad in (0, -1, 51, 1.5, "two"):
        assert (await add(client, me, PANI_PURI, bad)).status_code == 422, bad
    await add(client, me, PANI_PURI, 50)
    assert (await add(client, me, PANI_PURI, 1)).status_code == 409  # 51 in two steps
    assert (await change(client, me, PANI_PURI, -1)).status_code == 422
    assert contents(await view(client, me)) == {PANI_PURI: 50}


async def test_unknown_dishes(client, new_user):
    me = await new_user()
    assert (await add(client, me, "D9999")).status_code == 404
    assert (await change(client, me, PANI_PURI, 2)).status_code == 404  # real, but not in the cart


async def test_an_allergy_added_later_flags_the_cart(client, new_user):
    me = await new_user()
    await add(client, me, DABELI)
    await client.patch("/api/profile", json={"allergens": ["peanut"]}, headers=me)
    assert (await view(client, me))["items"][0]["blocked_because"] == ["contains peanut, which you're allergic to"]
    assert (await change(client, me, DABELI, 2)).status_code == 409
    assert (await change(client, me, DABELI, 0)).status_code == 200  # taking it out always works


async def test_a_restaurant_closing_later_flags_the_cart(client, db, new_user):
    me = await new_user()
    await add(client, me, PANI_PURI)
    await db.execute(update(Restaurant).where(Restaurant.id == "R109").values(is_open=False))
    db.expire_all()
    assert (await view(client, me))["items"][0]["blocked_because"] == ["the restaurant is closed"]


async def test_adds_at_the_same_moment_are_all_counted(database_url):
    """Uses separate, real connections, because the usual test session can't do two things at once."""
    engine = create_async_engine(database_url)
    user = User(diet=Diet.NONVEG, allergens=[], city="Bengaluru", is_eval=True)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session, session.begin():
            session.add(user)

        async def add_one():
            async with AsyncSession(engine) as session, session.begin():
                await cart.add_to_cart(session, user, PANI_PURI)

        await asyncio.gather(*(add_one() for _ in range(5)))
        async with AsyncSession(engine) as session:
            assert (await cart.view_cart(session, user)).items[0].quantity == 5
    finally:
        async with AsyncSession(engine) as session, session.begin():
            await session.execute(delete(User).where(User.id == user.id))
        await engine.dispose()
