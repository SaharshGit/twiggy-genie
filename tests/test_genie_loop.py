"""Genie's loop, with a scripted model and the real MCP server. How well the real model behaves is for the evals."""

import json

import pytest

from twiggy.genie_agent.harness import loop
from twiggy.genie_agent.harness.loop import Answer, ToolFinished, ToolStarted, run_turn
from twiggy.genie_agent.harness.tools import open_toolbox
from twiggy.genie_agent.llm.client import Reply, ToolCall
from twiggy.genie_agent.llm.models import ModelError

PANI_PURI, PEANUT_DABELI = "D2707", "D2711"


def reply(text: str = "", *calls: tuple[str, dict | None]) -> Reply:
    tool_calls = [ToolCall(f"c{n}", name, arguments) for n, (name, arguments) in enumerate(calls)]
    message = {"role": "assistant", "content": text, "tool_calls": [
        {"id": call.id, "function": {"name": call.name, "arguments": json.dumps(call.arguments, default=str)}}
        for call in tool_calls]}
    return Reply(message, text, tool_calls, "scripted", tokens_in=10, tokens_out=5, cost=0.01, seconds=0.1)


@pytest.fixture
def genie(server_url, token, monkeypatch):
    """`events, messages = await genie([first reply, second reply, ...], allergens=["peanut"])`"""

    async def talk(script: list, **profile):
        left = iter(script)

        async def ask(http, messages, tools, on_text) -> Reply:
            assert {tool["function"]["name"] for tool in tools} >= {"search_restaurants", "place_order"}
            step = next(left)
            if isinstance(step, Exception):
                raise step
            return step

        monkeypatch.setattr(loop.llm, "ask", ask)
        messages = [{"role": "user", "content": "hi"}]
        async with open_toolbox(f"{server_url}/mcp", await token(**profile)) as toolbox:
            events = []
            await run_turn(None, toolbox, messages, events.append)
            return events, messages

    return talk


async def test_tools_run_in_order_and_the_model_sees_the_results(genie):
    events, messages = await genie([
        reply("", ("add_to_cart", {"dish_id": PANI_PURI, "quantity": 2}), ("preview_order", {})),
        reply("Shall I place it?"),
    ])
    assert [type(event) for event in events] == [ToolStarted, ToolFinished, ToolStarted, ToolFinished, Answer]
    assert events[3].result.data["total"] == 184
    answer = events[-1]
    assert (answer.text, answer.finished, answer.steps, answer.tool_calls) == ("Shall I place it?", True, 2, 2)
    assert answer.cost == pytest.approx(0.02)
    assert [message["role"] for message in messages] == ["user", "assistant", "tool", "tool", "assistant"]
    assert [message["tool_call_id"] for message in messages[2:4]] == ["c0", "c1"]
    assert json.loads(messages[3]["content"])["total"] == 184


async def test_a_refusal_goes_back_to_the_model(genie, monkeypatch):
    lines = []
    monkeypatch.setattr(loop.log, "info", lambda text, *values: lines.append(text % values))
    events, messages = await genie(
        [reply("", ("add_to_cart", {"dish_id": PEANUT_DABELI})), reply("It has peanut.")], allergens=["peanut"])
    assert not events[1].result.ok
    assert "contains peanut" in messages[2]["content"]
    assert lines[0].startswith("Genie replied: answered, 2 steps, 1 tool calls, refused: add_to_cart, ₹0.020")


@pytest.mark.parametrize("name, arguments", [
    ("add_to_cart", None), ("add_to_cart", {"dish_id": PANI_PURI, "quantity": -1}), ("no_such_tool", {}),
])
async def test_a_wrong_call_does_not_end_the_chat(genie, name, arguments):
    events, messages = await genie([reply("", (name, arguments)), reply("Sorry, let me try again.")])
    assert not events[1].result.ok and messages[2]["content"]
    assert events[-1].finished


async def test_a_model_going_in_circles_is_stopped(genie):
    events, messages = await genie([reply("", ("view_cart", {}))] * (loop.MAX_STEPS + 1))
    assert (events[-1].finished, events[-1].steps, events[-1].text) == (False, loop.MAX_STEPS, loop.GAVE_UP)
    assert messages[-1] == {"role": "assistant", "content": loop.GAVE_UP}


async def test_a_slow_turn_is_stopped(genie, monkeypatch):
    monkeypatch.setattr(loop, "MAX_SECONDS", 0)
    events, _ = await genie([])
    assert events[-1].text == loop.GAVE_UP


@pytest.mark.parametrize("error", [ModelError("both down"), ValueError("our mistake")])
async def test_no_model_gives_a_polite_answer(genie, error):
    events, messages = await genie([error])
    assert events == [events[-1]] and events[-1].text == loop.NO_MODEL and not events[-1].finished
    assert messages[-1]["content"] == loop.NO_MODEL
