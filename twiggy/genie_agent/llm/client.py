"""Talking to the AI models: a conversation in, one reply out. The models themselves are chosen in models.py.

Genie's loop (running tools, when to stop) isn't here.
"""

import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

from twiggy.genie_agent.llm.models import BACKUP, MAIN, Message, Model, ModelError

log = logging.getLogger("uvicorn.error")

Tool = dict[str, Any]

# Our request itself is wrong. Another model would only hide the bug, so these aren't passed on to the backup.
OUR_MISTAKE = {400, 413, 422}
REST_AFTER_FAILURE = 60  # seconds without the main model after it fails, so users don't all wait for the same timeout


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] | None  # None if the model wrote something that isn't valid


@dataclass(frozen=True)
class Reply:
    message: Message  # add this to the conversation as it is
    text: str
    tool_calls: list[ToolCall]
    model: str
    tokens_in: int
    tokens_out: int
    cost: float  # rupees
    seconds: float


_main_rests_until = 0.0


async def ask(http: httpx.AsyncClient, messages: list[Message], tools: list[Tool]) -> Reply:
    """The next reply in this conversation: a text, or tools the model wants us to run."""
    global _main_rests_until
    if time.monotonic() >= _main_rests_until:
        try:
            return await ask_model(http, MAIN, messages, tools)
        except ModelError as error:
            _main_rests_until = time.monotonic() + REST_AFTER_FAILURE
            log.warning("The main model failed, so the backup answers for %s seconds: %s", REST_AFTER_FAILURE, error)
    return await ask_model(http, BACKUP, messages, tools)


async def ask_model(http: httpx.AsyncClient, model: Model, messages: list[Message], tools: list[Tool]) -> Reply:
    """Ask one particular model. Raises ModelError if a different model might do better."""
    body = {"model": model.name, "messages": [model.clean(message) for message in messages],
            "temperature": 0.2, "max_tokens": 2048, **model.options}
    if tools:
        body["tools"] = tools
    started = time.perf_counter()
    try:
        response = await http.post(model.url, headers=model.headers(), json=body, timeout=model.timeout)
    except httpx.TransportError as error:  # includes timeouts
        raise ModelError(f"{model.name}: {type(error).__name__}") from error
    if response.status_code in OUR_MISTAKE:
        raise ValueError(f"{model.name} refused our request ({response.status_code}): {response.text[:500]}")
    if response.status_code != 200:
        raise ModelError(f"{model.name} replied {response.status_code}: {response.text[:300]}")
    try:
        return _read(model, response.json(), time.perf_counter() - started)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ModelError(f"{model.name} sent a reply we can't read: {response.text[:300]}") from error


def _read(model: Model, data: dict[str, Any], seconds: float) -> Reply:
    message = data["choices"][0]["message"]
    usage = data.get("usage") or {}
    tokens_in, tokens_out = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
    remembered = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0  # part of tokens_in
    price_in, price_remembered, price_out = model.prices
    text, tool_calls = message.get("content") or "", message.get("tool_calls") or []
    if not text and not tool_calls:
        raise ValueError("empty reply")
    return Reply(
        message=message,
        text=text,
        tool_calls=[ToolCall(call["id"], call["function"]["name"], _arguments(call["function"].get("arguments")))
                    for call in tool_calls],
        model=model.name,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost=((tokens_in - remembered) * price_in + remembered * price_remembered + tokens_out * price_out) / 1_000_000,
        seconds=seconds,
    )


def _arguments(written: str | None) -> dict[str, Any] | None:
    try:
        arguments = json.loads(written or "{}")
    except ValueError:
        return None
    return arguments if isinstance(arguments, dict) else None
