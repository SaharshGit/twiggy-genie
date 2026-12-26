# Twiggy Genie

Order food by talking to an AI assistant. Twiggy is a food delivery backend with an MCP server, so any MCP-capable
assistant can search, fill a cart and order, safely: the allergen, diet and confirmation rules are in the backend's
code, not in a prompt.

- **Live app:** https://twiggy-genie-732738364378.asia-southeast1.run.app (API docs at [/docs](https://twiggy-genie-732738364378.asia-southeast1.run.app/docs))
- **MCP server:** `https://twiggy-genie-732738364378.asia-southeast1.run.app/mcp`

> In progress. The backend, the MCP server and Genie are live. Genie's web page and the eval results are still to come.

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

It makes a new test user and talks to `/api/chat`, the address that the web page will use. Add `--help` for the options.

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

## Connect an MCP client

Replace `tw_YOUR_TOKEN` with your token.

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

## Tests

```bash
uv run pytest                                      # everything; needs the local database
uv run python -m evals.contract                    # 16 ordering tasks and traps, through /mcp, on the running app
uv run python -m evals.contract https://twiggy-genie-732738364378.asia-southeast1.run.app  # the same, on the live app
```

## Deployment

The app runs on Google Cloud Run in Singapore, next to its Neon Postgres database. A push to the connected GitHub branch
builds the `Dockerfile` and deploys it. The database address is in Secret Manager, and the app runs as a service account
that can read only that secret.

After adding a migration, run it on the live database: `scripts/on-neon.sh uv run alembic upgrade head`
