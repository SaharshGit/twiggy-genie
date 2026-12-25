"""The rules the database enforces by itself, whatever the application code does."""

from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from twiggy.db.models import Cart, CartItem, Confirmation, Diet, Dish, Order, Restaurant, User, VegType


def restaurant() -> Restaurant:
    return Restaurant(id="R1", name="Test Kitchen", city="Pune", cuisine="Chinese", description="", lat=18.5, lng=73.8,
                      rating=4.0, open_hours="10:00-23:00", is_open=True, price_band=1)


def dish(**changes) -> Dish:
    values = dict(id="D1", restaurant_id="R1", name="Noodles", veg_type=VegType.VEG, jain_friendly=False, spice_level=0,
                  allergens=["gluten", "soy"], price=200, prep_minutes=10, rating=4.0)
    return Dish(**values | changes)


def user(**changes) -> User:
    values = dict(diet=Diet.VEG, allergens=["peanut"], city="Pune", address="Test address", lat=18.5, lng=73.8)
    return User(**values | changes)


async def save(db, *rows):
    for row in rows:
        db.add(row)
        await db.flush()


def test_migrations_match_the_models(database_url):
    command.check(Config("alembic.ini"))  # fails if a model changed without a migration


async def test_lists_and_spice_level_zero_are_stored(db):
    await save(db, restaurant(), dish())
    db.expire_all()
    saved = await db.get(Dish, "D1")
    assert saved.allergens == ["gluten", "soy"]
    assert saved.spice_level == 0


@pytest.mark.parametrize("bad, rule", [
    ({"spice_level": 6}, "ck_dishes_spice_level"),
    ({"price": 0}, "ck_dishes_price"),
    ({"restaurant_id": "R404"}, "dishes_restaurant_id_fkey"),
])
async def test_bad_dishes_are_refused(db, bad, rule):
    await save(db, restaurant())
    with pytest.raises(IntegrityError, match=rule):
        await save(db, dish(**bad))


async def test_a_user_has_only_one_cart(db):
    someone = user()
    await save(db, someone)
    await save(db, Cart(user_id=someone.id))
    with pytest.raises(IntegrityError, match="carts_user_id_key"):
        await save(db, Cart(user_id=someone.id))


async def test_cart_quantity_must_be_positive(db):
    someone = user()
    await save(db, restaurant(), dish(), someone)
    cart = Cart(user_id=someone.id)
    await save(db, cart)
    with pytest.raises(IntegrityError, match="ck_cart_items_quantity"):
        await save(db, CartItem(cart_id=cart.id, dish_id="D1", quantity=0))


def confirmation(owner: User) -> Confirmation:
    return Confirmation(id="c1", user_id=owner.id, cart_fingerprint="x", total=200, needs_second_yes=False,
                        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10))


def order(owner: User) -> Order:
    return Order(user_id=owner.id, restaurant_id="R1", confirmation_id="c1", total=200, address="Test address",
                 eta_minutes=30)


async def test_one_confirmation_can_never_make_two_orders(db):
    someone = user()
    await save(db, restaurant(), someone)
    await save(db, confirmation(someone), order(someone))
    with pytest.raises(IntegrityError, match="orders_confirmation_id_key"):
        await save(db, order(someone))


async def test_deleting_a_user_deletes_everything_of_theirs(db):
    someone = user()
    await save(db, restaurant(), dish(), someone)
    await save(db, Cart(user_id=someone.id), confirmation(someone), order(someone))
    await db.execute(delete(User).where(User.id == someone.id))
    for table in (Cart, Confirmation, Order):
        assert await db.scalar(select(func.count()).select_from(table)) == 0
