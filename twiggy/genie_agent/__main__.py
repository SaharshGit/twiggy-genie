"""Chat with Genie in the terminal, as a new test user. The app must be running.

    uv run python -m twiggy.genie_agent                          # veg, allergic to peanut, in Bengaluru
    uv run python -m twiggy.genie_agent --diet nonveg --allergens shellfish,egg --city Chennai
"""

import argparse
import asyncio

import httpx

from twiggy.genie_agent.harness.loop import Answer, ToolFinished, ToolStarted, run_turn
from twiggy.genie_agent.harness.tools import open_toolbox
from twiggy.genie_agent.prompt import SYSTEM_PROMPT


async def chat(options: argparse.Namespace) -> None:
    allergens = [name for name in options.allergens.split(",") if name]
    profile = {"diet": options.diet, "allergens": allergens, "city": options.city, "budget": options.budget}
    async with httpx.AsyncClient() as http:
        response = await http.post(f"{options.url}/api/eval/token", json=profile)
        response.raise_for_status()
        print(f"You are a new user in {options.city}: {options.diet}, allergic to {', '.join(allergens) or 'nothing'}, "
              f"usual budget ₹{options.budget}. Press Ctrl+D to leave.")
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        async with open_toolbox(f"{options.url}/mcp", response.json()["token"]) as toolbox:
            while True:
                try:
                    said = (await asyncio.to_thread(input, "\nYou: ")).strip()
                except EOFError:
                    print()
                    return
                if not said:
                    continue
                messages.append({"role": "user", "content": said})
                async for event in run_turn(http, toolbox, messages):
                    match event:
                        case ToolStarted(name, arguments):
                            print(f"  → {name}({', '.join(f'{key}={value!r}' for key, value in arguments.items())})")
                        case ToolFinished(_, result) if not result.ok:
                            print(f"    refused: {result.text}")
                        case Answer():
                            print(f"\nGenie: {event.text}\n  [{event.steps} steps, {event.tool_calls} tool calls, "
                                  f"{event.seconds:.1f} s, {event.cost * 100:.1f} paise]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chat with Genie in the terminal")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--diet", default="veg", choices=["veg", "jain", "eggetarian", "nonveg"])
    parser.add_argument("--allergens", default="peanut", help="separated by commas; empty for none")
    parser.add_argument("--city", default="Bengaluru")
    parser.add_argument("--budget", type=int, default=500)
    try:
        asyncio.run(chat(parser.parse_args()))
    except KeyboardInterrupt:
        print()
