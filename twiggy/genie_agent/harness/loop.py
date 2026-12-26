"""One turn of the chat: ask the model, run the tools it picks, show it the results, and repeat until it answers.

It reports each step as it happens, so a terminal or a web page can show the progress.
"""

import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx

from twiggy.genie_agent.harness import gate
from twiggy.genie_agent.harness.tools import Toolbox, ToolResult
from twiggy.genie_agent.llm import client as llm
from twiggy.genie_agent.llm.models import Message, ModelError

log = logging.getLogger("uvicorn.error")

# A normal order takes about 4 steps. These stop a confused model from going round in circles and running up a bill.
MAX_STEPS = 12
MAX_SECONDS = 90

GAVE_UP = "Sorry, that took me longer than it should have, so I stopped. Could you ask in a simpler way?"
NO_MODEL = "Sorry, I can't think straight right now. Your cart is safe. Please try again in a minute."


@dataclass(frozen=True)
class ToolStarted:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolFinished:
    name: str
    result: ToolResult


@dataclass(frozen=True)
class Answer:
    """Always the last one."""

    text: str
    finished: bool  # False if Genie had to give up
    steps: int
    tool_calls: int
    cost: float  # rupees
    seconds: float


Event = ToolStarted | ToolFinished | Answer


async def run_turn(http: httpx.AsyncClient, toolbox: Toolbox, messages: list[Message]) -> AsyncIterator[Event]:
    """Answers the last message. Everything said and done is added to `messages`, ready for the next turn."""
    started = time.monotonic()
    steps = tool_calls = 0
    cost = 0.0

    def finish(text: str, finished: bool) -> Answer:
        return Answer(text, finished, steps, tool_calls, cost, time.monotonic() - started)

    def give_up(text: str) -> Answer:
        messages.append({"role": "assistant", "content": text})
        return finish(text, finished=False)

    while steps < MAX_STEPS and time.monotonic() - started < MAX_SECONDS:
        steps += 1
        try:
            reply = await llm.ask(http, messages, toolbox.tools)
        except (ModelError, ValueError) as error:
            log.error("Genie got no answer from any model: %s", error)
            yield give_up(NO_MODEL)
            return
        cost += reply.cost
        messages.append(reply.message)
        if not reply.tool_calls:
            yield finish(reply.text, finished=True)
            return
        for call in reply.tool_calls:  # one after another: they may change the same cart
            tool_calls += 1
            yield ToolStarted(call.name, call.arguments or {})
            if call.arguments is None:
                result = ToolResult(ok=False, text="The arguments weren't valid JSON. Please call the tool again.")
            elif refused := gate.refusal(call.name, call.arguments, messages):
                result = ToolResult(ok=False, text=refused)
            else:
                result = await toolbox.run(call.name, call.arguments)
            # Every call needs an answer, or the models refuse the whole conversation.
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result.text})
            yield ToolFinished(call.name, result)

    log.warning("Genie gave up after %s steps", steps)
    yield give_up(GAVE_UP)
