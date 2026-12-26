"""Following an order as it happens, on the real server: the stream is /api/orders/{id}/live."""

import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_orders import PANI_PURI
from twiggy.api import orders
from twiggy.db.models import Order


@pytest.fixture(autouse=True)
def look_often(monkeypatch):
    monkeypatch.setattr(orders, "LOOK_EVERY", 0.05)


@pytest.fixture
async def http(server_url, token):
    headers = {"Authorization": f"Bearer {await token()}"}
    async with httpx.AsyncClient(base_url=server_url, headers=headers, timeout=10) as client:
        yield client


@pytest.fixture
async def order_id(http):
    await http.post("/api/cart/items", json={"dish_id": PANI_PURI})
    preview = (await http.post("/api/orders/preview")).json()
    placed = (await http.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]})).json()
    return placed["order"]["order_id"]


async def statuses(response: httpx.Response):
    async for line in response.aiter_lines():
        if line.startswith("data: "):
            yield json.loads(line.removeprefix("data: "))["status"]


async def test_each_step_arrives_and_the_stream_ends(http, order_id, database_url):
    engine = create_async_engine(database_url)
    async with http.stream("GET", f"/api/orders/{order_id}/live") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        steps = statuses(response)
        assert await anext(steps) == "PLACED"
        for seconds, status in [(31, "ACCEPTED"), (181, "OUT_FOR_DELIVERY"), (301, "DELIVERED")]:
            placed_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
            async with engine.begin() as db:
                await db.execute(update(Order).where(Order.id == uuid.UUID(order_id)).values(placed_at=placed_at))
            assert await anext(steps) == status
        assert [step async for step in steps] == []
    await engine.dispose()


async def test_cancelling_shows_up_too(http, order_id):
    async with http.stream("GET", f"/api/orders/{order_id}/live") as response:
        steps = statuses(response)
        assert await anext(steps) == "PLACED"
        await http.post(f"/api/orders/{order_id}/cancel")
        assert [step async for step in steps] == ["CANCELLED"]


async def test_only_your_own_order(http, order_id, server_url, token):
    address = f"{server_url}/api/orders/{order_id}/live"
    async with httpx.AsyncClient() as other:
        assert (await other.get(address)).status_code == 401
        headers = {"Authorization": f"Bearer {await token()}"}
        assert (await other.get(address, headers=headers)).status_code == 404
