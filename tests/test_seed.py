import json

import pytest
from sqlalchemy import delete, func, select, update

from twiggy.db.models import Dish, Restaurant
from twiggy.db.seed import DATASET, seed


@pytest.fixture(autouse=True)
async def empty_catalogue(db):
    """The test database starts with the catalogue loaded; these tests need it empty."""
    await db.execute(delete(Dish))
    await db.execute(delete(Restaurant))


async def count(db, table) -> int:
    return await db.scalar(select(func.count()).select_from(table))


async def test_seeding_twice_adds_nothing_twice(db):
    await seed(db)
    await seed(db)
    assert await count(db, Restaurant) == 120
    assert await count(db, Dish) == 3000


async def test_seeding_again_repairs_a_changed_row(db):
    await seed(db)
    await db.execute(update(Dish).where(Dish.id == "D0001").values(price=1))
    await seed(db)
    assert await db.scalar(select(Dish.price).where(Dish.id == "D0001")) == 343


async def test_every_value_matches_the_dataset(db):
    await seed(db)
    for table, file in ((Restaurant, "restaurants.json"), (Dish, "dishes.json")):
        expected = {row["id"]: row for row in json.loads((DATASET / file).read_text(encoding="utf-8"))}
        columns = list(next(iter(expected.values())))
        saved = await db.execute(select(*(getattr(table, column) for column in columns)))
        assert {row.id: dict(row._mapping) for row in saved} == expected
