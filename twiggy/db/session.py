"""Database connection: one engine per process, one short session per piece of work."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from twiggy.config import get_settings


@lru_cache(maxsize=1)
def engine() -> AsyncEngine:
    # pool_pre_ping checks a connection before using it: Neon closes them when the database goes to sleep.
    return create_async_engine(get_settings().database_url.get_secret_value(), pool_pre_ping=True)


@asynccontextmanager
async def session() -> AsyncIterator[AsyncSession]:
    """`async with session() as db:` saves everything at the end, or nothing if there was an error."""
    async with AsyncSession(engine(), expire_on_commit=False) as db, db.begin():
        yield db
