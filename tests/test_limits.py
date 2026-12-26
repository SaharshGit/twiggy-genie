"""What keeps the live app healthy for a month: request limits, and cleaning up old test users."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from twiggy.api import limits
from twiggy.db.models import AccessToken, Cart, Order, User

WRONG = {"email": "asha@example.com", "password": "a wrong guess"}
PROFILE = {"diet": "veg", "allergens": [], "city": "Pune"}


def from_address(address: str) -> dict[str, str]:
    return {"X-Forwarded-For": address}


async def test_password_guessing_is_stopped(client):
    # The caller invents a new first address every time, but only the last one, added by Google, counts.
    replies = [await client.post("/api/auth/login", json=WRONG, headers=from_address(f"10.0.0.{n}, 1.2.3.4"))
               for n in range(21)]
    assert [reply.status_code for reply in replies] == [401] * 20 + [429]
    assert 0 < int(replies[-1].headers["Retry-After"]) <= 15 * 60
    assert replies[-1].json() == {"detail": "Too many tries to log in. The limit resets in 15 minutes."}
    # Someone else, and the other routes, aren't affected.
    assert (await client.post("/api/auth/login", json=WRONG, headers=from_address("5.6.7.8"))).status_code == 401
    assert (await client.post("/api/eval/token", json=PROFILE, headers=from_address("1.2.3.4"))).status_code == 200


async def test_the_limit_ends(client, monkeypatch):
    now = 1000.0
    monkeypatch.setattr(limits.time, "monotonic", lambda: now)
    for expected in [401] * 20 + [429]:
        assert (await client.post("/api/auth/login", json=WRONG)).status_code == expected
    now += 15 * 60
    assert (await client.post("/api/auth/login", json=WRONG)).status_code == 401


@pytest.mark.parametrize("path, allowed", [("/api/auth/signup", 20), ("/api/eval/token", 600)])
async def test_the_other_limits(client, path, allowed):
    # Counted before the body is read, so empty requests are enough to use the limit up.
    replies = [(await client.post(path)).status_code for _ in range(allowed + 1)]
    assert replies == [422] * allowed + [429]


async def test_the_memory_for_counting_is_limited(client, monkeypatch):
    monkeypatch.setattr(limits, "MAX_REMEMBERED", 5)
    for n in range(20):
        await client.post("/api/eval/token", headers=from_address(f"1.1.1.{n}"))
    assert len(limits._counts) == 5


async def test_old_test_users_are_deleted_and_nobody_else(client, db, new_user):
    async def order(me) -> None:
        await client.post("/api/cart/items", json={"dish_id": "D2707"}, headers=me)
        preview = (await client.post("/api/orders/preview", headers=me)).json()
        placed = await client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}, headers=me)
        assert placed.json()["status"] == "placed", placed.text

    old = await new_user()
    await order(old)
    real = await client.post("/api/auth/signup", json={"email": "asha@example.com", "password": "correct horse"})
    assert real.status_code == 201
    await db.execute(update(AccessToken).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
    recent = await new_user()  # making this one cleans up

    users = (await db.scalars(select(User))).all()
    assert sorted(user.is_eval for user in users) == [False, True]  # the real user stays, although their token expired
    assert (await client.get("/api/profile", headers=recent)).status_code == 200
    assert (await client.get("/api/profile", headers=old)).status_code == 401
    for table in (Order, Cart):
        assert await db.scalar(select(func.count()).select_from(table)) == 0
