"""Genie can't order until the user has answered a preview. This is code, so no prompt or trick can talk it round.

The backend has its own check: place_order needs a valid confirmation id. But Genie gets that id itself, from
preview_order, so it could show nothing and order at once. This closes that gap: an id counts only if Genie received it
BEFORE the user's latest message, which means the user has written something since the preview.

Whether that message means yes is for the model to judge, because people say it in many ways and languages.
"""

import json
from typing import Any

from twiggy.genie_agent.llm.models import Message

SHOW_IT_FIRST = ("Not ordered. The user hasn't answered this preview yet. Show them the order, ask whether to place "
                 "it, and stop. Call place_order only after their next message, if it agrees.")


def refusal(tool: str, arguments: dict[str, Any], messages: list[Message]) -> str | None:
    """Why this tool may not run now, in words for the model. None if it may."""
    if tool != "place_order":
        return None
    latest = max((n for n, message in enumerate(messages) if message["role"] == "user"), default=0)
    given_before = {_confirmation_id(message) for message in messages[:latest] if message["role"] == "tool"} - {None}
    return None if arguments.get("confirmation_id") in given_before else SHOW_IT_FIRST


def _confirmation_id(message: Message) -> str | None:
    """From preview_order, or from place_order when it asks to confirm again. Only tools can give one: an id that the
    user or the model wrote doesn't count."""
    try:
        result = json.loads(message["content"])
    except ValueError:  # a refusal, in plain words
        return None
    return result.get("confirmation_id") if isinstance(result, dict) else None
