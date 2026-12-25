"""Shared test setup.

Tests use their own database, twiggy_test, in the same local Postgres. It's recreated for every run by the real
migrations, so the tests also prove that the migrations work. Your development data (database twiggy) isn't touched.
"""

import asyncio

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from twiggy.config import get_settings

TEST_DB = "twiggy_test"


async def _recreate(dev_url) -> None:
    engine = create_async_engine(dev_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with engine.connect() as conn:
        await conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        await conn.execute(text(f"CREATE DATABASE {TEST_DB}"))
    await engine.dispose()


@pytest.fixture(scope="session")
def database_url():
    dev_url = make_url(get_settings().database_url.get_secret_value())
    assert dev_url.host in ("localhost", "127.0.0.1"), "tests only run against the local database, never the live one"
    asyncio.run(_recreate(dev_url))
    test_url = dev_url.set(database=TEST_DB).render_as_string(hide_password=False)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", test_url)  # wins over .env
        get_settings.cache_clear()
        command.upgrade(Config("alembic.ini"), "head")
        yield test_url
    get_settings.cache_clear()


@pytest.fixture
async def db(database_url):
    """A session whose changes are undone after each test, so tests can't affect each other."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.connect() as conn:
        outer = await conn.begin()
        async with AsyncSession(bind=conn, expire_on_commit=False,
                                join_transaction_mode="create_savepoint") as session:
            yield session
        await outer.rollback()
    await engine.dispose()
