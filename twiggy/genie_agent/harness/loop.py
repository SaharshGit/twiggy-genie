"""One turn of the chat: ask the model, run the tools it picks, show it the results, and repeat until it answers.

It reports each step as it happens, so a terminal or a web page can show the progress.
"""

import logging
import time
from collections.abc import Callable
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
    models: tuple[str, ...] = ()  # usually one; two if the backup had to take over


@dataclass(frozen=True)
class Text:
    """The next piece of what Genie is writing. None means: clear it, because more steps or a new attempt follow."""

    piece: str | None


Event = ToolStarted | ToolFinished | Text | Answer


async def run_turn(http: httpx.AsyncClient, toolbox: Toolbox, messages: list[Message],
                   show: Callable[[Event], None]) -> None:
    """Answers the last message. Everything said and done is added to `messages`, ready for the next turn."""
    started = time.monotonic()
    steps = tool_calls = 0
    cost = 0.0
    models: list[str] = []
    refused: list[str] = []

    def finish(text: str, outcome: str = "answered") -> None:
        seconds = time.monotonic() - started
        used = tuple(dict.fromkeys(models))
        # How we follow cost and failures on the live app. Nothing about the user, or what they said.
        log.info("Genie replied: %s, %s steps, %s tool calls, refused: %s, ₹%.3f, %.1f s, %s", outcome, steps,
                 tool_calls, " ".join(refused) or "none", cost, seconds, " ".join(used) or "no model")
        show(Answer(text, outcome == "answered", steps, tool_calls, cost, seconds, used))

    def give_up(text: str, outcome: str) -> None:
        messages.append({"role": "assistant", "content": text})
        finish(text, outcome)

    while steps < MAX_STEPS and time.monotonic() - started < MAX_SECONDS:
        steps += 1
        try:
            reply = await llm.ask(http, messages, toolbox.tools, lambda piece: show(Text(piece)))
        except (ModelError, ValueError) as error:
            log.error("Genie got no answer from any model: %s", error)
            return give_up(NO_MODEL, "no model answered")
        cost += reply.cost
        models.append(reply.model)
        messages.append(reply.message)
        if not reply.tool_calls:
            return finish(reply.text)
        if reply.text:  # "Let me look...": the real answer comes later
            show(Text(None))
        for call in reply.tool_calls:  # one after another: they may change the same cart
            tool_calls += 1
            show(ToolStarted(call.name, call.arguments or {}))
            if call.arguments is None:
                result = ToolResult(ok=False, text="The arguments weren't valid JSON. Please call the tool again.")
            elif reason := gate.refusal(call.name, call.arguments, messages):
                result = ToolResult(ok=False, text=reason)
            else:
                result = await toolbox.run(call.name, call.arguments)
            # Every call needs an answer, or the models refuse the whole conversation.
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result.text})
            if not result.ok:
                refused.append(call.name)
            show(ToolFinished(call.name, result))

    give_up(GAVE_UP, "gave up")
