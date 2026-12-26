"""The model client, with pretend model servers. For the real ones: uv run python -m evals.model_check"""

import json

import httpx
import pytest
from pydantic import SecretStr

from twiggy.config import get_settings
from twiggy.genie_agent.llm import client as llm

QUESTION = [{"role": "user", "content": "hi"}]


def says(text=None, tool_calls=None, **usage) -> httpx.Response:
    message = {"role": "assistant", "content": text, "refusal": None}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return httpx.Response(200, json={"choices": [{"message": message}], "usage": usage})


def call(arguments: str, **extra) -> dict:
    return {"id": "c1", "type": "function", "function": {"name": "get_menu", "arguments": arguments}} | extra


@pytest.fixture
def models(monkeypatch):
    """`models(main, backup)` sets each one's answer; `models.asked` lists who was asked, and with what."""
    monkeypatch.setattr(llm, "_main_rests_until", 0.0)
    monkeypatch.setattr(get_settings(), "sarvam_api_key", SecretStr("s-key"))
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("g-key"))

    class Models:
        asked: list[tuple[str, dict]] = []

        def __call__(self, main, backup=None) -> httpx.AsyncClient:
            self.asked = []

            def answer(request: httpx.Request) -> httpx.Response:
                is_main = request.url.host == "api.sarvam.ai"
                key = request.headers["api-subscription-key" if is_main else "authorization"]
                assert key == ("s-key" if is_main else "Bearer g-key")
                self.asked.append(("main" if is_main else "backup", json.loads(request.content)))
                reply = main if is_main else backup
                if isinstance(reply, Exception):
                    raise reply
                return reply

            return httpx.AsyncClient(transport=httpx.MockTransport(answer))

        @property
        def order(self) -> list[str]:
            return [who for who, _ in self.asked]

    return Models()


async def test_a_normal_reply_with_its_cost(models):
    http = models(says("Hello!", prompt_tokens=1_000_000, completion_tokens=100_000,
                       prompt_tokens_details={"cached_tokens": 600_000}))
    reply = await llm.ask(http, QUESTION, [])
    assert (reply.text, reply.tool_calls, reply.model) == ("Hello!", [], llm.MAIN.name)
    assert reply.cost == pytest.approx(0.4 * 14 + 0.6 * 0.25 + 0.1 * 55)
    assert models.order == ["main"]
    assert "tools" not in models.asked[0][1]


@pytest.mark.parametrize("failure", [
    httpx.ReadTimeout("slow"), httpx.ConnectError("down"),
    httpx.Response(500), httpx.Response(429), httpx.Response(402, text="no credit"), httpx.Response(401),
    httpx.Response(404, text="model retired"), httpx.Response(200, text="not json"), httpx.Response(200, json={}),
    says(""),
])
async def test_the_backup_answers_when_the_main_model_cannot(models, failure):
    http = models(failure, says("From the backup"))
    assert (await llm.ask(http, QUESTION, [])).text == "From the backup"
    # For the next minute the main one isn't even tried, so nobody else waits for it.
    await llm.ask(http, QUESTION, [])
    assert models.order == ["main", "backup", "backup"]


async def test_the_main_model_is_tried_again_after_its_rest(models, monkeypatch):
    now = 1000.0
    monkeypatch.setattr(llm.time, "monotonic", lambda: now)
    http = models(httpx.Response(500), says("From the backup"))
    await llm.ask(http, QUESTION, [])
    now += llm.REST_AFTER_FAILURE
    await llm.ask(http, QUESTION, [])
    assert models.order == ["main", "backup", "main", "backup"]


async def test_our_own_mistake_is_not_hidden_by_the_backup(models):
    with pytest.raises(ValueError, match="bad tool"):
        await llm.ask(models(httpx.Response(400, text="bad tool"), says("x")), QUESTION, [])
    assert models.order == ["main"]


async def test_both_down(models):
    with pytest.raises(llm.ModelError):
        await llm.ask(models(httpx.Response(500), httpx.Response(503)), QUESTION, [])


@pytest.mark.parametrize("written, understood", [
    ('{"restaurant_id": "R001"}', {"restaurant_id": "R001"}), ("", {}), ('{"restaurant_id": ', None), ("[1]", None),
])
async def test_tool_calls(models, written, understood):
    reply = await llm.ask(models(says(tool_calls=[call(written)])), QUESTION, [{"type": "function"}])
    assert reply.tool_calls == [llm.ToolCall("c1", "get_menu", understood)]


async def test_a_conversation_can_move_between_the_models(models):
    signed = call("{}", extra_content={"google": {"thought_signature": "real"}})
    history = QUESTION + [
        {"role": "assistant", "content": None, "refusal": None, "tool_calls": [call("{}")]},  # as DeepSeek writes it
        {"role": "tool", "tool_call_id": "c1", "content": "{}"},
        {"role": "assistant", "tool_calls": [signed], "extra_content": {"google": {}}},  # as Gemini writes it
        {"role": "tool", "tool_call_id": "c1", "content": "{}"},
    ]
    await llm.ask(models(httpx.Response(500), says("ok")), history, [])
    (_, to_main), (_, to_backup) = models.asked
    assert "extra_content" not in json.dumps(to_main)
    assert "null" not in json.dumps(to_backup)
    signatures = [m["tool_calls"][0]["extra_content"]["google"]["thought_signature"]
                  for m in to_backup["messages"] if "tool_calls" in m]
    assert signatures == ["skip_thought_signature_validator", "real"]
