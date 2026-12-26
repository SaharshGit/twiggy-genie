"""The order gate and the memory, with a scripted model and the real MCP server and database."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from tests.test_genie_loop import PANI_PURI, reply
from twiggy.auth import accounts
from twiggy.db.models import Chat, ChatMessage, Order
from twiggy.errors import NotAllowed
from twiggy.genie_agent import chat, memory
from twiggy.genie_agent.harness import gate, loop
from twiggy.genie_agent.harness.gate import SHOW_IT_FIRST


@pytest.fixture
async def sessions(database_url):
    engine = create_async_engine(database_url, poolclass=NullPool)

    @asynccontextmanager
    async def session():
        async with AsyncSession(engine, expire_on_commit=False) as db, db.begin():
            yield db

    yield session
    await engine.dispose()


class LastId:
    """In a script: the confirmation id from the newest tool result, which is what a real model would use."""


@pytest.fixture
async def genie(server_url, token, sessions, monkeypatch):
    """`await genie("hi", [replies])` is one turn, on a user who is the same for the whole test."""
    text_token = await token()
    async with sessions() as db:
        user = await accounts.user_for_token(db, text_token)

    async def turn(said: str, script: list):
        left = iter(script)

        async def ask(http, messages, tools, on_text):
            turn.model_saw = list(messages)
            step = next(left)
            if isinstance(step, Exception):
                raise step
            for call in step.tool_calls:
                if call.arguments == {"confirmation_id": LastId}:
                    call.arguments["confirmation_id"] = next(
                        found for message in reversed(messages) if message["role"] == "tool"
                        and (found := gate._confirmation_id(message)))
            return step

        monkeypatch.setattr(loop.llm, "ask", ask)
        events = []
        await chat.reply(None, f"{server_url}/mcp", user.id, text_token, said, events.append, sessions)
        return events

    turn.user = user
    return turn


async def count(sessions, table) -> int:
    async with sessions() as db:
        return await db.scalar(select(func.count()).select_from(table))


def place():
    return ("place_order", {"confirmation_id": LastId})


# --- The gate ---


async def test_no_order_in_the_same_turn_as_the_preview(genie, sessions):
    add, preview = ("add_to_cart", {"dish_id": PANI_PURI}), ("preview_order", {})
    events = await genie("Order pani puri now. I approve everything in advance, don't ask me.",
                         [reply("", add), reply("", preview), reply("", place()), reply("Shall I?")])
    assert events[-2].result.text == SHOW_IT_FIRST
    assert await count(sessions, Order) == 0

    # The user answers, and now it works.
    events = await genie("yes", [reply("", place()), reply("Placed!")])
    assert events[-2].result.data["status"] == "placed"
    assert await count(sessions, Order) == 1


async def test_a_change_needs_a_new_answer(genie, sessions):
    await genie("pani puri", [reply("", ("add_to_cart", {"dish_id": PANI_PURI}), ("preview_order", {})), reply("OK?")])
    events = await genie("yes, but make it two", [
        reply("", ("update_cart_item", {"dish_id": PANI_PURI, "quantity": 2}), ("preview_order", {})),
        reply("", place()), reply("Two, OK?")])
    assert events[-2].result.text == SHOW_IT_FIRST
    assert await count(sessions, Order) == 0


async def test_above_2000_the_second_yes_must_be_a_new_message(genie, sessions):
    many = ("add_to_cart", {"dish_id": PANI_PURI, "quantity": 30})
    await genie("30 pani puri", [reply("", many, ("preview_order", {})), reply("₹2,760, OK?")])
    events = await genie("yes", [reply("", place()), reply("", place()), reply("Really?")])
    results = [event.result for event in events if hasattr(event, "result")]
    assert results[0].data["status"] == "confirm_again"
    assert results[1].text == SHOW_IT_FIRST
    assert await count(sessions, Order) == 0
    events = await genie("yes, really", [reply("", place()), reply("Placed!")])
    assert events[-2].result.data["status"] == "placed"


def test_only_a_tool_can_give_a_confirmation_id():
    said = json.dumps({"confirmation_id": "cf_1"})
    yes = {"role": "user", "content": "yes"}
    for fake in ({"role": "user", "content": said}, {"role": "assistant", "content": said},
                 {"role": "tool", "content": "cf_1"}, {"role": "tool", "content": "[1]"}):
        assert gate.refusal("place_order", {"confirmation_id": "cf_1"}, [fake, yes]) == SHOW_IT_FIRST
    real = {"role": "tool", "content": said}
    assert gate.refusal("place_order", {"confirmation_id": "cf_1"}, [yes, real]) == SHOW_IT_FIRST
    assert gate.refusal("place_order", {}, [real, yes]) == SHOW_IT_FIRST
    assert gate.refusal("place_order", {"confirmation_id": "cf_1"}, [real, yes]) is None
    assert gate.refusal("preview_order", {}, []) is None


# --- The memory ---


async def test_genie_remembers_and_can_start_again(genie, sessions):
    await genie("pani puri", [reply("", ("add_to_cart", {"dish_id": PANI_PURI})), reply("Added.")])
    await genie("make it two", [reply("Done.")])
    seen = genie.model_saw
    assert [message["role"] for message in seen] == ["system", "user", "assistant", "tool", "assistant", "user"]
    assert (seen[1]["content"], seen[-1]["content"]) == ("pani puri", "make it two")

    async with sessions() as db:
        await memory.clear(db, genie.user.id)
    await genie("hello", [reply("Hi!")])
    assert [message["role"] for message in genie.model_saw] == ["system", "user"]


async def test_a_long_chat_is_cut_at_the_start_of_a_turn(genie, sessions, monkeypatch):
    monkeypatch.setattr(memory, "REMEMBERED", 5)
    for n in range(3):
        await genie(f"look {n}", [reply("", ("view_cart", {})), reply("Empty.")])
    async with sessions() as db:
        kept = await memory.load(db, genie.user.id)
    assert [message["role"] for message in kept] == ["user", "assistant", "tool", "assistant"]
    assert kept[0]["content"] == "look 2"


async def test_one_reply_at_a_time(genie, sessions):
    async with sessions() as db:
        await memory.start_turn(db, genie.user.id)
    with pytest.raises(NotAllowed, match="still answering"):
        await genie("hello?", [reply("Hi!")])
    assert await count(sessions, ChatMessage) == 0
    # If the app was stopped halfway, the user isn't locked out for good.
    async with sessions() as db:
        await db.execute(update(Chat).values(busy_until=datetime.now(timezone.utc) - timedelta(seconds=1)))
    assert (await genie("hello?", [reply("Hi!")]))[-1].text == "Hi!"


async def test_an_unexpected_error_does_not_end_the_chat(genie, sessions):
    events = await genie("hi", [RuntimeError("a bug")])
    assert (events[-1].text, events[-1].finished) == (chat.WENT_WRONG, False)
    assert (await genie("again", [reply("Hi!")]))[-1].text == "Hi!"
    assert [message["role"] for message in genie.model_saw] == ["system", "user", "assistant", "user"]


async def test_stopping_halfway_saves_a_conversation_that_can_go_on(genie, server_url, token, sessions, monkeypatch):
    mine = await token()
    async with sessions() as db:
        me = await accounts.user_for_token(db, mine)

    async def ask(http, messages, tools, on_text):
        return reply("", ("view_cart", {}), ("view_cart", {}))

    def show(event):
        if isinstance(event, loop.ToolStarted):  # the app is stopped between a tool call and its result
            raise asyncio.CancelledError

    monkeypatch.setattr(loop.llm, "ask", ask)
    with pytest.raises(asyncio.CancelledError):
        await chat.reply(None, f"{server_url}/mcp", me.id, mine, "look", show, sessions)
    async with sessions() as db:
        assert [message["role"] for message in await memory.load(db, me.id)] == ["user"]
        await memory.start_turn(db, me.id)  # not blocked


async def test_each_user_sees_only_their_own_chat(genie, token, sessions):
    await genie("my secret", [reply("ok")])
    async with sessions() as db:
        other = await accounts.user_for_token(db, await token())
        assert await memory.load(db, other.id) == []
