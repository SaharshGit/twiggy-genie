"""Talking to the AI models: a conversation in, one reply out, streamed. The models are chosen in models.py.

Genie's loop (running tools, when to stop) isn't here.
"""

import json
import logging
import time
from collections.abc import Callable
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


OnText = Callable[[str | None], None]  # receives the text piece by piece; None means "forget it, I'm starting again"

_main_rests_until = 0.0


async def ask(http: httpx.AsyncClient, messages: list[Message], tools: list[Tool],
              on_text: OnText = lambda piece: None) -> Reply:
    """The next reply in this conversation: a text, or tools the model wants us to run."""
    global _main_rests_until
    if time.monotonic() >= _main_rests_until:
        try:
            return await ask_model(http, MAIN, messages, tools, on_text)
        except ModelError as error:
            _main_rests_until = time.monotonic() + REST_AFTER_FAILURE
            log.warning("The main model failed, so the backup answers for %s seconds: %s", REST_AFTER_FAILURE, error)
            on_text(None)  # it may have failed in the middle of a sentence
    return await ask_model(http, BACKUP, messages, tools, on_text)


async def ask_model(http: httpx.AsyncClient, model: Model, messages: list[Message], tools: list[Tool],
                    on_text: OnText = lambda piece: None) -> Reply:
    """Ask one particular model. Raises ModelError if a different model might do better."""
    body = {"model": model.name, "messages": [model.clean(message) for message in messages],
            "temperature": 0.2, "max_tokens": 2048, "stream": True, "stream_options": {"include_usage": True},
            **model.options}
    if tools:
        body["tools"] = tools
    started = time.perf_counter()
    try:
        async with http.stream("POST", model.url, headers=model.headers(), json=body,
                               timeout=model.timeout) as response:
            if response.status_code != 200:
                problem = f"{model.name} replied {response.status_code}: {(await response.aread())[:500]!r}"
                raise ValueError(problem) if response.status_code in OUR_MISTAKE else ModelError(problem)
            message, usage = await _read(response, on_text)
    except httpx.TransportError as error:  # includes timeouts
        raise ModelError(f"{model.name}: {type(error).__name__}") from error
    except (KeyError, IndexError, TypeError, AttributeError, json.JSONDecodeError) as error:
        raise ModelError(f"{model.name} sent a reply we can't read: {error!r}") from error
    return _reply(model, message, usage, time.perf_counter() - started)


async def _read(response: httpx.Response, on_text: OnText) -> tuple[Message, dict[str, Any]]:
    """Puts the pieces of a streamed reply together into one message."""
    message: Message = {"role": "assistant", "content": ""}
    calls: list[dict[str, Any]] = []
    usage: dict[str, Any] = {}
    finished = False
    async for line in response.aiter_lines():
        if not line.startswith("data:") or line == "data: [DONE]":
            continue
        chunk = json.loads(line.removeprefix("data:"))
        if "error" in chunk:
            raise ModelError(f"failed halfway: {str(chunk['error'])[:300]}")
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or []:  # the last chunk may hold only the usage
            finished = finished or bool(choice.get("finish_reason"))
            delta = choice.get("delta") or {}
            if text := delta.get("content"):
                message["content"] += text
                on_text(text)
            if extra := delta.get("extra_content"):  # Gemini's signature
                message["extra_content"] = extra
            for piece in delta.get("tool_calls") or []:
                _add_piece(calls, piece)
    if not finished or not (message["content"] or calls):
        raise ModelError("the reply was empty or cut off")
    if calls:
        message["tool_calls"] = [{key: value for key, value in call.items() if key != "index"} for call in calls]
    return message, usage


def _add_piece(calls: list[dict[str, Any]], piece: dict[str, Any]) -> None:
    """DeepSeek numbers its calls and sends the arguments in pieces. Gemini sends whole calls, without a number."""
    number = piece.get("index")
    same = [call for call in calls
            if (call["index"] == number if number is not None else call["id"] == piece.get("id"))]
    if same:
        same[0]["function"]["arguments"] += piece["function"].get("arguments") or ""
        return
    extra = {"extra_content": piece["extra_content"]} if piece.get("extra_content") else {}
    calls.append({"index": number, "id": piece["id"], "type": "function", **extra, "function": {
        "name": piece["function"]["name"], "arguments": piece["function"].get("arguments") or ""}})


def _reply(model: Model, message: Message, usage: dict[str, Any], seconds: float) -> Reply:
    tokens_in, tokens_out = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
    remembered = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0  # part of tokens_in
    price_in, price_remembered, price_out = model.prices
    return Reply(
        message=message,
        text=message["content"],
        tool_calls=[ToolCall(call["id"], call["function"]["name"], _arguments(call["function"]["arguments"]))
                    for call in message.get("tool_calls", [])],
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
