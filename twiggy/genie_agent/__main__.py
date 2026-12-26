"""Chat with Genie in the terminal, through /api/chat like the web page. The app must be running.

    uv run python -m twiggy.genie_agent                          # a new user: veg, allergic to peanut, in Bengaluru
    uv run python -m twiggy.genie_agent --diet nonveg --allergens shellfish,egg --city Chennai
    uv run python -m twiggy.genie_agent --token tw_...           # go on with an earlier chat

Type /new to start a new conversation, and press Ctrl+D to leave.
"""

import argparse
import asyncio
import json

import httpx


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
    async with httpx.AsyncClient(timeout=120) as http:
        token = options.token or await new_token(http, options)
        address, headers = f"{options.url}/api/chat", {"Authorization": f"Bearer {token}"}
        while True:
            try:
                said = (await asyncio.to_thread(input, "\nYou: ")).strip()
            except EOFError:
                print()
                return
            if said == "/new":
                (await http.delete(address, headers=headers)).raise_for_status()
                print("  A new conversation. Your cart is as it was.")
            elif said:
                async with http.stream("POST", address, headers=headers, json={"message": said}) as response:
                    if response.status_code != 200:
                        print(f"  {response.status_code}: {(await response.aread()).decode()}")
                        continue
                    name = ""
                    async for line in response.aiter_lines():
                        if line.startswith("event: "):
                            name = line.removeprefix("event: ")
                        elif line.startswith("data: "):
                            show(name, json.loads(line.removeprefix("data: ")))


def show(name: str, data: dict) -> None:
    match name:
        case "tool_started":
            print(f"  → {data['name']}({', '.join(f'{key}={value!r}' for key, value in data['arguments'].items())})")
        case "tool_finished" if not data["ok"]:
            print(f"    refused: {data['message']}")
        case "tool_finished" if data["name"] == "preview_order":  # the web page shows this as a card
            order = data["data"]
            print(f"    {order['restaurant_name']}: "
                  + ", ".join(f"{line['quantity']} × {line['name']}" for line in order["items"])
                  + f". ₹{order['total']}, {order['eta_minutes']} minutes, to {order['address']}")
        case "text":
            print(data["piece"] or "\n", end="", flush=True)
        case "answer":
            if not data["finished"]:  # Genie had to stop, so this text didn't arrive in pieces
                print(data["text"], end="")
            print(f"\n  [{data['steps']} steps, {data['tool_calls']} tool calls, {data['seconds']:.1f} s, "
                  f"{data['cost'] * 100:.1f} paise]")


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
