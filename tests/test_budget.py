"""Genie's daily limit, on the real server with a scripted model."""

from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_chat_api import events, http, script  # noqa: F401 (fixtures)
from tests.test_genie_loop import reply
from twiggy.config import get_settings
from twiggy.errors import LimitReached
from twiggy.genie_agent import budget


@pytest.fixture(autouse=True)
async def days(database_url):
    engine = create_async_engine(database_url)

    async def run(sql: str):
        async with engine.begin() as db:
            return await db.execute(text(sql))

    await run("DELETE FROM genie_days")
    yield run
    await run("DELETE FROM genie_days")
    await engine.dispose()


async def test_the_limit_says_why_and_when_it_resets(http, script, monkeypatch, days):  # noqa: F811
    monkeypatch.setattr(get_settings(), "genie_rupees_per_day", 0.02)  # a scripted reply costs 0.01
    monkeypatch.setattr(budget, "now", lambda: datetime(2026, 12, 26, 18, 39, 30, tzinfo=budget.INDIA))
    script(reply("one"), reply("two"), reply("three"))
    for expected in ("one", "two"):
        assert events(await http.post("/api/chat", json={"message": "hi"}))[-1][1]["text"] == expected
    assert (await days("SELECT day::text, round(rupees::numeric, 4)::text, replies FROM genie_days")).all() == [
        ("2026-12-26", "0.0200", 2)]

    refused = await http.post("/api/chat", json={"message": "hi"})
    assert refused.status_code == 429
    assert refused.json()["detail"] == ("Genie has reached today's limit for AI messages. The limit resets in 5 hours "
                                        "21 minutes. Until then you can still change your cart and follow your order.")
    assert int(refused.headers["Retry-After"]) == 5 * 3600 + 20 * 60 + 31
    chat = (await http.get("/api/chat")).json()
    assert not chat["answering"] and len(chat["messages"]) == 4  # the refused message isn't kept, and nothing is stuck
    assert (await http.get("/api/cart")).status_code == 200

    monkeypatch.setattr(budget, "now", lambda: datetime(2026, 12, 27, 0, 0, 1, tzinfo=budget.INDIA))
    assert events(await http.post("/api/chat", json={"message": "hi"}))[-1][1]["text"] == "three"


@pytest.mark.parametrize("seconds, words", [
    (0.5, "1 minute"), (59, "1 minute"), (60, "2 minutes"), (3599, "1 hour"), (3700, "1 hour 2 minutes"),
    (24 * 3600 - 1, "24 hours"),
])
def test_waiting_time_in_words(seconds, words):
    assert LimitReached("Full.", seconds).message == f"Full. The limit resets in {words}."
