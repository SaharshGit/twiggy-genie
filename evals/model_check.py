"""Are the real AI models working? Costs a few paise. Needs only the API keys: no database and no running app.

    uv run python -m evals.model_check

Each model must use one tool, read the answer, and use a second tool with what it learned. The third round starts with
the main model and lets the backup take over halfway, which is what happens when the main one goes down.
"""

import asyncio
import json
import sys

import httpx

from twiggy.genie_agent.llm.client import ask_model
from twiggy.genie_agent.llm.models import BACKUP, MAIN


def tool(name: str, description: str, argument: str) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": {argument: {"type": "string"}}, "required": [argument]}}}


TOOLS = [tool("find_dish", "Find a dish's id by its name", "name"), tool("get_price", "The price of a dish", "dish_id")]
ANSWERS = {"find_dish": {"dish_id": "D77"}, "get_price": {"rupees": 137}}  # the models can't guess these


async def check(http: httpx.AsyncClient, models: list) -> str | None:
    """Models take turns in this order; the last one continues to the end. Returns what went wrong, if anything."""
    messages = [{"role": "user", "content": "How much does the masala dosa cost? Use the tools."}]
    used = []
    for step in range(5):
        reply = await ask_model(http, models[min(step, len(models) - 1)], messages, TOOLS)
        print(f"    {reply.model:<25} {reply.seconds:4.1f}s  {reply.cost * 100:5.2f} paise  "
              + (", ".join(f"{call.name}({call.arguments})" for call in reply.tool_calls) or reply.text))
        messages.append(reply.message)
        if not reply.tool_calls:
            good = used == [("find_dish", None), ("get_price", "D77")] and "137" in reply.text
            return None if good else f"wrong tools or answer: {used}"
        for call in reply.tool_calls:
            used.append((call.name, (call.arguments or {}).get("dish_id")))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(ANSWERS.get(call.name))})
    return "it never finished"


async def main() -> int:
    failed = 0
    async with httpx.AsyncClient() as http:
        for title, models in (("Main model", [MAIN]), ("Backup model", [BACKUP]),
                              ("Backup takes over halfway", [MAIN, BACKUP]), ("And back again", [BACKUP, MAIN])):
            print(title)
            try:
                problem = await check(http, models)
            except Exception as error:  # one model being down shouldn't hide how the other is doing
                problem = f"{type(error).__name__}: {error}"
            print(f"  {'FAIL: ' + problem if problem else 'ok'}\n")
            failed += problem is not None
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
