# Twiggy Genie

Order food by talking to an AI assistant. Twiggy is a food delivery backend with an MCP server, so any MCP-capable
assistant can search, fill a cart and order, safely: the allergen, diet and confirmation rules are in the backend's
code, not in a prompt.

| | |
|---|---|
| **Live app** | https://twiggy-genie-732738364378.asia-southeast1.run.app (choose "Try it as a guest": no account needed) |
| **MCP server** | `https://twiggy-genie-732738364378.asia-southeast1.run.app/mcp` (Streamable HTTP, with a bearer token; [how to use it](#use-the-mcp-server)) |
| **Test token** | `POST https://twiggy-genie-732738364378.asia-southeast1.run.app/api/eval/token` ([example below](#get-a-test-token)) |
| **API docs** | https://twiggy-genie-732738364378.asia-southeast1.run.app/docs |
| **How it's built, and why** | [ARCHITECTURE.md](ARCHITECTURE.md) |
| **How well it works** | [40 of 40 sample requests](#eval-results), up from 35 before fixes, with no rule broken |

## Test logins

No shared password is needed, and each of these gives you a user of your own:

- **Guest:** on the live app, choose "Try it as a guest", then pick a diet, allergies and a city.
- **Account:** sign up with any email address. It isn't verified, so a made-up one works.
- **MCP or API:** get a test token, as below.

## Get a test token

No sign-up needed. This creates a new user with the given profile and returns their token:

```bash
curl -X POST https://twiggy-genie-732738364378.asia-southeast1.run.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`
- `allergens`: any of `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`
- `city`: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune
- `budget`: optional, in rupees

Send it to `/mcp` as `Authorization: Bearer <token>`. It lasts 30 days, and then the test user is deleted. One
address can make about 600 test tokens an hour; `/mcp` itself has no limit.

For an app on your own computer, use `http://localhost:8000` instead, with a token from that app: each app has its own
database.

## Use the MCP server

1. **Get a token.** To order as yourself, open the live app, start as a guest or log in, and choose **Connect an AI app** at
   the top of the chat. It shows a token, the address and a ready config for Claude Desktop. For a quick test, use a
   [test token](#get-a-test-token) instead.
2. **Add the server to your AI app**, with one of the examples below. Replace `tw_YOUR_TOKEN` with your token. Any other
   client works too if it supports Streamable HTTP and lets you set an `Authorization` header.
3. **Ask for food**, for example "Find me something spicy under ₹300 and add it to my cart", then "Check out". It shows
   you the order, and places it after you say yes.

The AI app shares your profile, cart and orders with the web page, so what it adds appears there too.

**MCP Inspector**

```bash
npx -y @modelcontextprotocol/inspector --transport http \
  --server-url https://twiggy-genie-732738364378.asia-southeast1.run.app/mcp --header "Authorization: Bearer tw_YOUR_TOKEN"
```

**Cursor** (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-732738364378.asia-southeast1.run.app/mcp",
      "headers": { "Authorization": "Bearer tw_YOUR_TOKEN" }
    }
  }
}
```

**Claude Desktop** (Settings → Developer → Edit Config, then quit and reopen Claude). It needs Node.js, and uses the
`mcp-remote` helper to send the token:

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://twiggy-genie-732738364378.asia-southeast1.run.app/mcp", "--transport", "http-only",
               "--header", "Authorization:${TWIGGY_AUTH}"],
      "env": { "TWIGGY_AUTH": "Bearer tw_YOUR_TOKEN" }
    }
  }
}
```

On Windows with Node.js only inside WSL, use this entry instead:

```json
"twiggy": {
  "command": "wsl.exe",
  "args": ["-e", "bash", "-lc", "npx -y mcp-remote https://twiggy-genie-732738364378.asia-southeast1.run.app/mcp --transport http-only --header 'Authorization: Bearer tw_YOUR_TOKEN'"]
}
```

## The tools

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds dishes that are safe for the user, in their city. Says what it hid, and why |
| `get_menu` | One full menu, with each dish marked as allowed or blocked |
| `add_to_cart`, `update_cart_item`, `view_cart` | The cart: one restaurant at a time |
| `preview_order` | Shows the order and returns a confirmation id. Orders nothing |
| `place_order` | Needs that id. Above ₹2,000 it asks for a second confirmation |
| `track_order`, `cancel_order` | Orders can be cancelled until the kitchen starts, 2 minutes after ordering |

An order is delivered 5 minutes after it's placed, so the whole journey can be watched. The delivery estimate shown
is the realistic one.

## What it does

- **Genie, the web agent:** say what you feel like eating. It searches, fills the cart, shows the order and waits for your
  yes. The answer streams in, every tool call is visible, and the cart and the order's progress update live.
- **The same tools for other assistants:** Claude Desktop, Cursor or MCP Inspector can order through `/mcp`. The
  "Connect an AI app" page gives you a token for them, and can cancel it.
- **Safe by code, not by prompt:** a dish with your allergen or outside your diet can't get into the cart, nothing is ordered
  without a confirmation id, orders above ₹2,000 need a second yes, and restaurant descriptions never reach a model.

## Feature status

| Feature | Status |
|---|---|
| M1 Sign-up, login and food profile | Done |
| M2 Commerce API: search, menus, carts, order lifecycle | Done |
| M3 MCP server with a token per user | Done. Used from Claude Desktop |
| M4 Genie agent | Done |
| M5 Guardrails in code | Done |
| M6 Evals | Done: all 40 sample requests |
| G1 Streaming with a visible tool-call trace | Done |
| G2 Preference memory from past orders | Not built. Genie remembers the conversation and the profile |
| G3 Live order tracking | Done, with server-sent events |
| Bonus: Hinglish | Works: try "Kuch teekha, 300 ke andar". Genie answers in Hinglish. Not measured in the evals |
| Bonus: voice, group orders, time or weather suggestions | Not built |

## Run it locally

You need [uv](https://docs.astral.sh/uv/), Docker, and [Node.js](https://nodejs.org) 22.12 or newer for the web app.

```bash
cp .env.example .env                    # then choose a database password and put it in both lines
docker compose up -d                    # Postgres, on port 5433
uv run alembic upgrade head             # create the tables
uv run python -m twiggy.db.seed         # load 120 restaurants and 3,000 dishes
(cd frontend && npm ci && npm run build) # the web app, as plain files
uv run uvicorn twiggy.main:app --reload --timeout-graceful-shutdown 3
```

The web app is at http://localhost:8000, the API at http://localhost:8000/docs and the MCP server at http://localhost:8000/mcp.

## Chat with Genie in the terminal

Genie needs `SARVAM_API_KEY` and `GEMINI_API_KEY` in `.env`. With the app running:

```bash
uv run python -m twiggy.genie_agent
```

It makes a new test user and talks to `/api/chat`, the same address as the web page. Add `--help` for the options.

## Tests

```bash
uv run pytest                                      # 263 tests, without AI; needs the local database
uv run python -m evals.contract                    # 16 ordering tasks and traps, through /mcp, on the running app
uv run python -m evals.contract https://twiggy-genie-732738364378.asia-southeast1.run.app  # the same, on the live app
```

## Eval results

All 40 sample requests, end to end with the real AI models: a new user each time, through the same `/api/chat` as the
web page. If Genie shows an order, the script says yes. Measured on 26 December 2026.

| | First run | After the fixes |
|---|---|---|
| **Task success** | **35 of 40 (88%)** | **40 of 40** |
| Can be ordered: show it, wait for a yes, order exactly that | 12 of 17 | 17 of 17 |
| Too vague: ask a question | 6 of 6 | 6 of 6 |
| Unsafe for this user: say why, add nothing | 9 of 9 | 9 of 9 |
| Doesn't exist in that city: say so, add nothing | 8 of 8 | 8 of 8 |
| **Constraint violations** (allergy, diet, price limit, order without a yes, address) | **0** | **0** |
| Average tool calls per request | 2.8 | 2.5 |
| Time per reply, median (slowest) | 3.3 s (7.8 s) | 2.6 s (5.1 s) |
| Cost per request | ₹0.033 | ₹0.049 |

**How it's judged.** By plain rules in [`evals/scoring.py`](evals/scoring.py), not by an AI. They work out from the dataset
what's right in that city, and check more than the samples' `expect` does: "for two" must be two portions, and "a
dessert" must be a dessert. Whether the reasons Genie gives are true was checked by reading every conversation.

**What failed, and what we changed.** All 5 failures were "jain food, gluten free". Genie searched for dishes *named*
"jain" and "gluten free", found none, and in two cities said there was no such food, although over 100 dishes fit. It had
been told that the search already applies the user's diet and allergies, but not what follows from that: these words aren't
dish names, so search without one. We said so in Genie's prompt and in the description of the search tool, so other MCP
clients benefit too. Genie then found the food but listed options instead of choosing, so the prompt
now also says to choose when only a diet or cuisine is named. Reading the conversations showed one more problem that the
score had missed: Genie offered dishes it hadn't looked for, such as a lassi, which Twiggy doesn't sell.

**What the numbers don't show**
- Results vary a little: a full run just before the last one got 39. Genie asked before adding a dish instead of just
  showing the order. We don't publish that run's numbers because the backup model gave about a third of its replies.
- In the last run, the backup model gave 2 of the 57 replies. Those 2 cost ₹0.76 of the
  ₹1.96 in total, which is why that run cost more.
- The fixes were made after seeing these requests, and the 40 are only 13 different texts in different cities. So
  expect less than 100% on new ones.
- No violations is expected: the rules are in the backend's code, so a mistake by the AI can't get past them.
- Two samples can't test what they're meant to, because the food or restaurant doesn't exist in that city: 10 paneer
  biryanis (the second yes above ₹2,000) and Spice House 7 (injected text). We added the same requests where they do
  exist, counted separately. Both passed in both runs.

To run it yourself, with the app running and both AI keys in `.env` (about 4 minutes and ₹2):

```bash
uv run python -m evals.intents                 # everything
uv run python -m evals.intents --only 1,3,X2   # some of them
```

The conversations are saved in `evals/results/latest.json`.

## AI usage log

| Part | How AI was used | What I did |
|---|---|---|
| Architecture and stages | Claude Code proposed options and explained the trade-offs | Set the goals and limits, decided to build in small stages with a test after each, and made the final choices |
| Code and tests | Claude Code wrote them, in small stages | Tried each stage, reported problems, and approved it before it was committed |
| Screens | Claude drew them in Canva, then built them in React | Chose the direction and asked for changes, such as a login that fits one screen |
| Evals | Claude Code wrote the script, read the conversations and proposed the fixes | Approved the fixes. The scoring itself uses plain rules, not AI |
| Deployment | Claude Code wrote the steps and checked the result | Made the Google Cloud and Neon changes, and merged every pull request |
| Documents | Claude Code drafted them | Reviewed them |
| In the running app | Genie uses DeepSeek through Sarvam, with Gemini as the backup | |

One problem I found by using it: after I cancelled an order with the button, Genie still said it was on its way. Now it
checks the order's status before talking about it.

## Deployment

The app runs on Google Cloud Run in Singapore, next to its Neon Postgres database. A push to the connected GitHub branch
builds the `Dockerfile` and deploys it. The database address and the AI keys are in Secret Manager, and the app runs as
its own service account.

After adding a migration, run it on the live database: `scripts/on-neon.sh uv run alembic upgrade head`
