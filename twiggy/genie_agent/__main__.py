"""Chat with Genie in the terminal, as a new test user. The app must be running on this computer.

    uv run python -m twiggy.genie_agent                          # veg, allergic to peanut, in Bengaluru
    uv run python -m twiggy.genie_agent --diet nonveg --allergens shellfish,egg --city Chennai
    uv run python -m twiggy.genie_agent --token tw_...           # go on with an earlier chat

Type /new to start a new conversation, and press Ctrl+D to leave.
"""

import argparse
import asyncio

import httpx

from twiggy.auth import accounts
from twiggy.db.session import session
from twiggy.errors import TwiggyError
from twiggy.genie_agent import memory
from twiggy.genie_agent.chat import reply
from twiggy.genie_agent.harness.loop import Answer, ToolFinished, ToolStarted


async def new_token(http: httpx.AsyncClient, options: argparse.Namespace) -> str:
    allergens = [name for name in options.allergens.split(",") if name]
    profile = {"diet": options.diet, "allergens": allergens, "city": options.city, "budget": options.budget}
    response = await http.post(f"{options.url}/api/eval/token", json=profile)
    response.raise_for_status()
    token = response.json()["token"]
    print(f"You are a new user in {options.city}: {options.diet}, allergic to {', '.join(allergens) or 'nothing'}, "
          f"usual budget ₹{options.budget}.\nTo come back to this chat later, add: --token {token}")
    return token


async def chat(options: argparse.Namespace) -> None:
    async with httpx.AsyncClient() as http:
        token = options.token or await new_token(http, options)
        async with session() as db:
            user = await accounts.user_for_token(db, token)
        if user is None:
            print("This token is wrong or has expired.")
            return
        while True:
            try:
                said = (await asyncio.to_thread(input, "\nYou: ")).strip()
            except EOFError:
                print()
                return
            if said == "/new":
                async with session() as db:
                    await memory.clear(db, user.id)
                print("  A new conversation. Your cart is as it was.")
            elif said:
                try:
                    async for event in reply(http, f"{options.url}/mcp", user.id, token, said):
                        show(event)
                except TwiggyError as error:
                    print(f"\nGenie: {error.message}")


def show(event) -> None:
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
    parser.add_argument("--token", help="an earlier user, instead of a new one")
    parser.add_argument("--diet", default="veg", choices=["veg", "jain", "eggetarian", "nonveg"])
    parser.add_argument("--allergens", default="peanut", help="separated by commas; empty for none")
    parser.add_argument("--city", default="Bengaluru")
    parser.add_argument("--budget", type=int, default=500)
    try:
        asyncio.run(chat(parser.parse_args()))
    except KeyboardInterrupt:
        print()
