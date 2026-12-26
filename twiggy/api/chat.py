"""The chat with Genie, for the web page. Genie itself is in twiggy/genie_agent/."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

import httpx
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from twiggy.api.deps import CurrentUser, Db, Token
from twiggy.api.limits import limit
from twiggy.errors import TwiggyError
from twiggy.genie_agent import memory
from twiggy.genie_agent.chat import Started, reply
from twiggy.genie_agent.harness.loop import Answer, Event, Text, ToolFinished, ToolStarted
from twiggy.genie_agent.llm.models import Message

router = APIRouter(prefix="/chat", tags=["genie"])

# asyncio may drop a task that nobody holds on to, so they're kept here until they finish.
_working: set[asyncio.Task] = set()


class Say(BaseModel):
    # Not \0: the database can't store it.
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000,
                                              pattern=r"^[^\x00]+$")] = Field(examples=["something spicy under ₹300"])


class Step(BaseModel):
    """One tool that Genie used: the same facts as in the events below."""

    name: str
    arguments: dict[str, Any]
    ok: bool
    message: str | None
    data: dict[str, Any] | None


class Said(BaseModel):
    by: Literal["user", "genie"]
    text: str
    steps: list[Step] = []  # what Genie did before answering


class Conversation(BaseModel):
    messages: list[Said]
    answering: bool  # Genie is still working on the last message: ask again in a moment


# Every message costs money, so there's a limit, though one that a person wouldn't reach.
@router.post("", dependencies=[Depends(limit("chat", 60, minutes=10, reached="That's 60 messages in 10 minutes, which is the most I can take."))], response_class=StreamingResponse,
             responses={200: {"content": {"text/event-stream": {}}}, 409: {"description": "Still answering"},
                        429: {"description": "A limit was reached: the reply says when it resets"}})
async def say(request: Request, user: CurrentUser, token: Token, body: Say) -> StreamingResponse:
    """Send a message to Genie. The reply is a stream of events, each with its data as JSON:

    - `tool_started` {name, arguments} and `tool_finished` {name, ok, message, data}: what Genie is doing
    - `text` {piece}: the next piece of what Genie is writing. If piece is null, clear what was written so far
    - `answer` {text, finished, steps, tool_calls, cost, seconds, models}: the whole answer, always last

    If you stop listening, Genie still finishes, and GET /api/chat has the answer.
    """
    events: asyncio.Queue[Started | Event | TwiggyError | None] = asyncio.Queue()
    # Genie uses this same app's /mcp, on the port that this request came in on.
    mcp_url = f"http://127.0.0.1:{request.scope['server'][1]}/mcp"

    async def work() -> None:
        try:
            async with httpx.AsyncClient() as http:
                await reply(http, mcp_url, user.id, token, body.message, events.put_nowait)
        except TwiggyError as error:
            events.put_nowait(error)
        finally:
            events.put_nowait(None)

    task = asyncio.create_task(work())  # on its own, so that it isn't stopped when the user closes the page
    _working.add(task)
    task.add_done_callback(_working.discard)

    first = await events.get()
    if isinstance(first, TwiggyError):  # still busy, or today's limit is reached: a normal error, before any streaming
        raise first
    return StreamingResponse(_stream(events), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


async def _stream(events: asyncio.Queue) -> AsyncIterator[str]:
    while (event := await events.get()) is not None:
        name, data = _describe(event)
        yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _describe(event: Event) -> tuple[str, dict]:
    match event:
        case ToolStarted(name, arguments):
            return "tool_started", {"name": name, "arguments": arguments}
        case ToolFinished(name, result):
            return "tool_finished", {"name": name, "ok": result.ok, "message": None if result.ok else result.text,
                                     "data": result.data}
        case Text(piece):
            return "text", {"piece": piece}
        case Answer():
            return "answer", {"text": event.text, "finished": event.finished, "steps": event.steps,
                              "tool_calls": event.tool_calls, "cost": event.cost, "seconds": event.seconds,
                              "models": list(event.models)}
    raise TypeError(event)


@router.get("")
async def conversation(db: Db, user: CurrentUser) -> Conversation:
    """The conversation so far, to show it again after the page is reloaded."""
    # Asked first: if Genie finishes in between, the page asks once too often instead of missing the answer.
    answering = await memory.is_answering(db, user.id)
    return Conversation(messages=_as_shown(await memory.load(db, user.id)), answering=answering)


def _as_shown(messages: list[Message]) -> list[Said]:
    """Puts what Genie did together with the answer it led to."""
    shown: list[Said] = []
    steps: list[Step] = []
    calls: dict[str, dict[str, Any]] = {}  # only the latest ones: a model may use the same id again later
    for message in messages:
        if message["role"] == "user":
            if steps:  # the app was stopped before Genie could answer
                shown.append(Said(by="genie", text="", steps=steps))
                steps = []
            shown.append(Said(by="user", text=message["content"]))
        elif message["role"] == "tool":
            steps.append(_step(calls[message["tool_call_id"]], message["content"]))
        elif message.get("tool_calls"):
            calls = {call["id"]: call["function"] for call in message["tool_calls"]}
        else:
            shown.append(Said(by="genie", text=message["content"], steps=steps))
            steps = []
    if steps:
        shown.append(Said(by="genie", text="", steps=steps))
    return shown


def _step(call: dict[str, Any], result: str) -> Step:
    data = _values(result)  # a tool that refused answers in plain words
    return Step(name=call["name"], arguments=_values(call["arguments"]) or {}, ok=data is not None,
                message=result if data is None else None, data=data)


def _values(text: str) -> dict[str, Any] | None:
    try:
        values = json.loads(text)
    except ValueError:
        return None
    return values if isinstance(values, dict) else None


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def new_conversation(db: Db, user: CurrentUser) -> None:
    """Forget the conversation. The cart and orders stay."""
    await memory.clear(db, user.id)
