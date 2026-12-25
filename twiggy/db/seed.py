"""Loads the restaurants and dishes from dataset/ into the database.

    uv run python -m twiggy.db.seed

Safe to run again: a row whose id already exists is updated, not added twice. Users, carts and orders aren't touched.
"""

import asyncio
import json
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.models import Base, Dish, Restaurant
from twiggy.db.session import engine, session

DATASET = Path(__file__).resolve().parents[2] / "dataset"


async def _upsert(db: AsyncSession, table: type[Base], file: str) -> int:
    rows = json.loads((DATASET / file).read_text(encoding="utf-8"))
    statement = insert(table)
    # "excluded" is Postgres's name for the new row that clashed with an existing id.
    new_values = {column: statement.excluded[column] for column in rows[0] if column != "id"}
    await db.execute(statement.on_conflict_do_update(index_elements=["id"], set_=new_values), rows)
    return len(rows)


async def seed(db: AsyncSession) -> dict[str, int]:
    """Restaurants first, because every dish must point at a restaurant that exists."""
    return {
        "restaurants": await _upsert(db, Restaurant, "restaurants.json"),
        "dishes": await _upsert(db, Dish, "dishes.json"),
    }


async def main() -> None:
    async with session() as db:  # all or nothing: an error halfway leaves the database as it was
        loaded = await seed(db)
    await engine().dispose()
    print(f"Loaded {loaded['restaurants']} restaurants and {loaded['dishes']} dishes.")


if __name__ == "__main__":
    asyncio.run(main())
