# Twiggy Genie

Order food by talking to an AI assistant. Twiggy is a food delivery backend with an MCP server, so any MCP-capable
assistant can search, fill a cart and order, safely: the allergen, diet and confirmation rules are in the backend's
code, not in a prompt.

> In progress. The backend and the MCP server work. Genie (our own web agent), the eval results and the live address
> are still to come.

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and Docker.

```bash
cp .env.example .env                    # then choose a database password and put it in both lines
docker compose up -d                    # Postgres, on port 5433
uv run alembic upgrade head             # create the tables
uv run python -m twiggy.db.seed         # load 120 restaurants and 3,000 dishes
uv run uvicorn twiggy.main:app --reload
```

The API is at http://localhost:8000/docs and the MCP server at http://localhost:8000/mcp.

## Get a test token

No sign-up needed. This creates a new user with the given profile and returns their token:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`
- `allergens`: any of `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`
- `city`: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune
- `budget`: optional, in rupees

Send it to `/mcp` as `Authorization: Bearer <token>`. It lasts 30 days.

## Connect an MCP client

Replace `tw_YOUR_TOKEN` with your token.

**MCP Inspector**

```bash
npx -y @modelcontextprotocol/inspector --transport http \
  --server-url http://localhost:8000/mcp --header "Authorization: Bearer tw_YOUR_TOKEN"
```

**Cursor** (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://localhost:8000/mcp",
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
      "args": ["-y", "mcp-remote", "http://localhost:8000/mcp", "--transport", "http-only",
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
  "args": ["-e", "bash", "-lc", "npx -y mcp-remote http://localhost:8000/mcp --transport http-only --header 'Authorization: Bearer tw_YOUR_TOKEN'"]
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
uv run python -m evals.contract https://ADDRESS    # the same, on a live address
```
