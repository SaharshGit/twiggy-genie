"""One message from the user and Genie's reply, remembered. This is what the terminal and the web page use."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from twiggy.db.session import session
from twiggy.genie_agent import budget, memory
from twiggy.genie_agent.harness.loop import Answer, Event, run_turn
from twiggy.genie_agent.harness.tools import open_toolbox
from twiggy.genie_agent.prompt import SYSTEM_PROMPT

log = logging.getLogger("uvicorn.error")

WENT_WRONG = "Sorry, something went wrong on my side. Please check your cart or latest order, and try again."


@dataclass(frozen=True)
class Started:
    """Always the first one: Genie was free, and is now working on this message."""


async def reply(http: httpx.AsyncClient, mcp_url: str, user_id: uuid.UUID, token: str, text: str,
                show: Callable[[Started | Event], None], sessions=session) -> None:
    """Shows each step as it happens; the last one is the Answer. Raises NotAllowed if Genie is still
    busy, and LimitReached if today's money is spent.

    The database is used only before and after, never held open while the model is thinking.
    """
    async with sessions() as db:
        await budget.check(db)
        await memory.start_turn(db, user_id)
    show(Started())
    spent = 0.0

    def show_and_count(event: Event) -> None:
        nonlocal spent
        if isinstance(event, Answer):
            spent = event.cost
        show(event)

    new = [{"role": "user", "content": text}]
    conversation = new
    try:
        async with sessions() as db:
            earlier = await memory.load(db, user_id)
        conversation = [{"role": "system", "content": SYSTEM_PROMPT}, *earlier, *new]
        async with open_toolbox(mcp_url, token) as toolbox:
            await run_turn(http, toolbox, conversation, show_and_count)
    except Exception:  # whatever it was, the user gets an answer and the chat can go on
        log.exception("Genie's turn failed")
        conversation.append({"role": "assistant", "content": WENT_WRONG})
        show(Answer(WENT_WRONG, finished=False, steps=0, tool_calls=0, cost=0, seconds=0))
    finally:  # also when the app is being stopped
        start = max(n for n, message in enumerate(conversation) if message["role"] == "user")
        async with sessions() as db:
            await memory.end_turn(db, user_id, conversation[start:])
            await budget.add(db, spent)
