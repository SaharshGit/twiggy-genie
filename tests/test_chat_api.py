"""/api/chat on the real server, with a scripted model."""

import asyncio
import json

import httpx
import pytest

from tests.test_genie_loop import PANI_PURI, reply
from twiggy.api.chat import _as_shown
from twiggy.genie_agent.harness import loop


@pytest.fixture
async def http(server_url, token):
    headers = {"Authorization": f"Bearer {await token()}"}
    async with httpx.AsyncClient(base_url=server_url, headers=headers, timeout=20) as client:
        yield client


@pytest.fixture
def script(monkeypatch):
    def use(*replies, wait: float = 0):
        left = iter(replies)

        async def ask(http, messages, tools, on_text):
            await asyncio.sleep(wait)
            step = next(left)
            for word in step.text.split(" "):
                on_text(word)
            return step

        monkeypatch.setattr(loop.llm, "ask", ask)

    return use


def events(response: httpx.Response) -> list[tuple[str, dict]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    blocks = [block.split("\n") for block in response.text.strip().split("\n\n")]
    return [(name.removeprefix("event: "), json.loads(data.removeprefix("data: "))) for name, data in blocks]


async def test_a_turn_is_streamed_and_remembered(http, script):
    script(reply("Let me", ("add_to_cart", {"dish_id": PANI_PURI, "quantity": 2})), reply("Added पानी\npuri"))
    seen = events(await http.post("/api/chat", json={"message": " two pani puri "}))
    assert [name for name, _ in seen] == [
        "text", "text", "text", "tool_started", "tool_finished", "text", "text", "answer"]
    assert seen[2][1] == {"piece": None}
    assert seen[3][1] == {"name": "add_to_cart", "arguments": {"dish_id": PANI_PURI, "quantity": 2}}
    assert seen[4][1]["ok"] and seen[4][1]["data"]["total"] == 184
    assert seen[-1][1]["text"] == "Added पानी\npuri" and seen[-1][1]["finished"]

    # After a reload, the page gets the same facts as it did while streaming.
    chat = (await http.get("/api/chat")).json()
    step = seen[3][1] | seen[4][1]
    assert chat == {"answering": False, "messages": [
        {"by": "user", "text": "two pani puri", "steps": []},
        {"by": "genie", "text": "Added पानी\npuri", "steps": [step]}]}
    assert (await http.delete("/api/chat")).status_code == 204
    assert (await http.get("/api/chat")).json()["messages"] == []
    assert (await http.get("/api/cart")).json()["total"] == 184


async def test_a_refused_step_is_remembered_as_refused(http, script):
    script(reply("", ("add_to_cart", {"dish_id": "D9999"})), reply("That dish doesn't exist."))
    seen = events(await http.post("/api/chat", json={"message": "add D9999"}))
    step = (await http.get("/api/chat")).json()["messages"][1]["steps"][0]
    assert not step["ok"] and step["data"] is None and step["message"]
    started, finished = [data for name, data in seen if name.startswith("tool_")]
    assert step == started | finished


def test_steps_without_an_answer_are_still_shown():
    """If the app is stopped halfway, the user should still see that something was ordered."""
    call = {"id": "1", "function": {"name": "place_order", "arguments": "{}"}}
    done = [{"role": "assistant", "content": "", "tool_calls": [call]},
            {"role": "tool", "tool_call_id": "1", "content": '{"status": "placed"}'}]
    shown = _as_shown([{"role": "user", "content": "yes"}, *done, {"role": "user", "content": "hello?"}])
    assert [(said.by, len(said.steps)) for said in shown] == [("user", 0), ("genie", 1), ("user", 0)]
    assert len(_as_shown([{"role": "user", "content": "yes"}, *done])[1].steps) == 1


async def test_genie_finishes_even_if_the_page_is_closed(http, script):
    script(reply("", ("view_cart", {})), reply("It's empty."), wait=0.3)
    async with http.stream("POST", "/api/chat", json={"message": "my cart?"}) as response:
        await anext(response.aiter_lines())  # and then the user leaves
    assert (await http.get("/api/chat")).json()["answering"]
    # Meanwhile, a second message and "new chat" have to wait.
    assert (await http.post("/api/chat", json={"message": "hello?"})).status_code == 409
    assert (await http.delete("/api/chat")).status_code == 409
    for _ in range(50):
        chat = (await http.get("/api/chat")).json()
        if not chat["answering"]:
            break
        await asyncio.sleep(0.1)
    assert [message["text"] for message in chat["messages"]] == ["my cart?", "It's empty."]


@pytest.mark.parametrize("body", [
    b'{"message": "  "}', b"{}", b'{"message": "a\\u0000b"}', b'{"message": "\\ud800"}',
    json.dumps({"message": "x" * 1001}).encode(),
])
async def test_messages_we_refuse(http, body):
    assert (await http.post("/api/chat", content=body, headers={"Content-Type": "application/json"})).status_code == 422
    assert not (await http.get("/api/chat")).json()["answering"]


async def test_login_and_limit(server_url, http):
    for method in ("GET", "POST", "DELETE"):
        assert (await httpx.AsyncClient().request(method, f"{server_url}/api/chat")).status_code == 401
    replies = [(await http.post("/api/chat", json={})).status_code for _ in range(60)]
    assert replies == [422] * 59 + [429]  # the POST above, without a login, counted too
