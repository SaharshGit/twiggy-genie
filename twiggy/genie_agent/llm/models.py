"""Which AI models Genie uses, and their settings. To change a model, change it here. The keys are in .env.

Two models, from two companies. If the main one is down, too slow or out of credit, the backup answers instead.
Both accept OpenAI's request format, so a conversation is a plain list of messages in that format.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from twiggy.config import get_settings

Message = dict[str, Any]

# Every cost in Genie is in rupees. Google charges in dollars, so its prices are converted here. The rate was 92 to 93
# in December 2026 and 95 on average over six months: slightly too high is better than counting too little.
RUPEES_PER_DOLLAR = 95


class ModelError(Exception):
    """No model could answer. The details are for the log, not for the user."""


@dataclass(frozen=True)
class Model:
    name: str
    url: str
    headers: Callable[[], dict[str, str]]
    clean: Callable[[Message], Message]  # each provider refuses some of the other's extra fields
    timeout: float
    # Rupees for 1 million tokens: new input, input the provider still remembers, output
    prices: tuple[float, float, float]
    options: dict[str, Any] = field(default_factory=dict)


def _key(setting: str) -> str:
    key = getattr(get_settings(), setting)
    if key is None:
        raise ModelError(f"{setting.upper()} is not set")
    return key.get_secret_value()


def _for_sarvam(message: Message) -> Message:
    message = {key: message[key] for key in ("role", "content", "tool_calls", "tool_call_id") if key in message}
    if "tool_calls" in message:
        message["tool_calls"] = [{key: call[key] for key in ("id", "type", "function")}
                                 for call in message["tool_calls"]]
    return message


def _for_gemini(message: Message) -> Message:
    message = {key: value for key, value in message.items() if value is not None and key != "refusal"}
    if "tool_calls" in message:
        # Gemini signs its own tool calls and refuses unsigned ones. This is Google's documented value for calls that
        # another model made: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/thought-signatures
        unsigned = {"extra_content": {"google": {"thought_signature": "skip_thought_signature_validator"}}}
        message["tool_calls"] = [unsigned | call for call in message["tool_calls"]]
    return message


MAIN = Model(
    name="deepseekv4.1-flash-1017",  # DeepSeek, run by Sarvam
    url="https://api.sarvam.ai/v2/chat/completions",
    headers=lambda: {"api-subscription-key": _key("sarvam_api_key")},
    clean=_for_sarvam,
    timeout=20,
    prices=(14, 0.25, 55),  # Sarvam's own model list, 26 Dec 2026, before GST
    options={"reasoning_effort": "none"},  # it orders correctly without "thinking", and answers in about a second
)
BACKUP = Model(
    name="gemini-3.5-flash-lite",
    url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    headers=lambda: {"Authorization": f"Bearer {_key('gemini_api_key')}"},
    clean=_for_gemini,
    timeout=30,
    prices=(0.30 * RUPEES_PER_DOLLAR, 0.03 * RUPEES_PER_DOLLAR, 2.50 * RUPEES_PER_DOLLAR),
)
