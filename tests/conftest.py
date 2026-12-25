"""Shared test setup.

Tests use their own database, twiggy_test, in the same local Postgres. It's recreated for every run by the real
migrations, so the tests also prove that the migrations work. Your development data (database twiggy) isn't touched.
"""

import asyncio
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from fastmcp import Client
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from twiggy.api import limits
from twiggy.api.deps import get_db
from twiggy.config import get_settings
from twiggy.db.seed import seed
from twiggy.main import app

TEST_DB = "twiggy_test"


async def _recreate(dev_url) -> None:
    engine = create_async_engine(dev_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with engine.connect() as conn:
        await conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        await conn.execute(text(f"CREATE DATABASE {TEST_DB}"))
    await engine.dispose()


async def _load_catalogue(url: str) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    async with AsyncSession(engine) as session, session.begin():
        await seed(session)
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
        asyncio.run(_load_catalogue(test_url))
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


@pytest.fixture(autouse=True)
def fresh_limits():
    limits.reset()


@pytest.fixture
async def client(db):
    """Sends requests to the real app, using the test database."""
    app.dependency_overrides[get_db] = lambda: db
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as http:
        yield http
    app.dependency_overrides.clear()


@pytest.fixture
def new_user(client):
    """`headers = await new_user(diet="jain")` creates a user the way the judges' tests do."""

    async def create(**profile) -> dict[str, str]:
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"} | profile
        response = await client.post("/api/eval/token", json=body)
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return create


@pytest.fixture(scope="session")
def server_url(database_url):
    """The whole app on a real port, for tests that connect the way an MCP client does. It uses the test database."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline, "the test server didn't start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
async def leave_no_users(database_url):
    """The real server really saves, so nothing is undone automatically. Deleting users deletes all that's theirs."""
    yield
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM users"))
    await engine.dispose()


@pytest.fixture
def connect(server_url, leave_no_users):
    """`async with connect(await token(diet="veg")) as mcp:` is what the judges' script does."""

    def make(token: str) -> Client:
        return Client(f"{server_url}/mcp", auth=token)

    return make


@pytest.fixture
def token(server_url, leave_no_users):
    async def create(**profile) -> str:
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"} | profile
        async with httpx.AsyncClient() as http:
            response = await http.post(f"{server_url}/api/eval/token", json=body)
        assert response.status_code == 200, response.text
        return response.json()["token"]

    return create
