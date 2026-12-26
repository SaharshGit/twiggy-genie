# Twiggy Genie: working notes

A hackathon project: a food delivery backend, its MCP server, and Genie, a web agent that orders through the same
MCP tools. `PROBLEM_STATEMENT.md` is the brief; read it before proposing changes. Hidden tests connect straight to
`/mcp`, so they never go through Genie.

## How we work
- Build in small stages. Explain each one, give exact test steps, then stop so the user can test it and ask questions.
- One branch and one pull request per piece of work, with one commit per part, made after the user has tested it.
- Tell the user when a pull request is needed, and give its title and description. Never merge one: the user does that.
- This repo is public. Secrets go only in `.env` (git-ignored) and, once live, in Google Secret Manager.
- build-social is a separate live site. Reuse its code by copying; never change that repo or its server from here.

## Architecture
- `ARCHITECTURE.md` explains the design to the judges: keep it true when the design changes.
- One FastAPI service: REST at `/api`, MCP at `/mcp`, and the React app.
- The React app is `frontend/`, served by `twiggy/web.py`. A new page's address goes in both `navigation.tsx` and `web.py`.
  Never answer unknown addresses with the web page: MCP clients try some while connecting and need a 404.
- The approved screens are in Canva: https://www.canva.com/d/FlMEaLrMSgWZEJI
- All business rules live in `twiggy/commerce/`. The REST routes, MCP tools and Genie contain none.
- Genie reaches commerce only through `/mcp`, with the user's own token, like any other MCP client.
- Genie is `twiggy/genie_agent/`: `llm/` (the models and the fallback), `harness/` (loop, tools, order gate), `prompt.py`,
  `memory.py`, and `chat.py`, which joins them. `twiggy/api/chat.py` streams it to the web page at `/api/chat`.
- Hosting: Cloud Run plus Neon Postgres, both in Singapore. Local development uses Postgres in Docker.
- Live at https://twiggy-genie-732738364378.asia-southeast1.run.app. A push to the branch connected in Cloud Build deploys it.
- The user runs Google Cloud changes themselves: give the steps, and use `gcloud` only to look, always with
  `--project=twiggy-genie-518818` (the default project is build-social).
- The live app must run unattended for about a month of judging.

## Rules that must hold
- One policy check covers diet, allergens, open status and city. It runs at add, preview and place, and no tool
  argument can loosen it.
- `place_order` needs a confirmation id that belongs to the user, matches the cart and total, hasn't expired and
  hasn't been used. Above ₹2,000 it needs a second confirmation.
- Restaurant descriptions contain prompt injections: never send the raw text to a model.
- No tool accepts a delivery address; it comes from the profile.
- Allergies not answered (`null`) is never the same as no allergies (`[]`). The web page must make people choose.
- Never replace an unavailable dish silently: say so and offer an alternative.

## Dataset facts
- Keep the ids as they are. Dish names repeat within a restaurant, so always act on ids.
- `is_open` alone decides whether a restaurant takes orders; `open_hours` is only displayed.
- `spice_level` runs 0 to 5, although `dataset/README.md` says 1 to 5.
- Some sample intents can't be met from the data (e.g. 5, 15, 20, 29, 34). The right answer is an honest "not available".

## Commands
- Local database: `docker compose up -d` (port 5433), then `uv run alembic upgrade head` and `uv run python -m twiggy.db.seed`
- After changing `twiggy/db/models.py`: `uv run alembic revision --autogenerate -m "what changed"`, then read the file it made
- On the live database, e.g. for a migration, which a deployment does not run: `scripts/on-neon.sh <command>`
- Run: `uv run uvicorn twiggy.main:app --reload --timeout-graceful-shutdown 3`, then open http://localhost:8000. Without
  the last option, a restart waits for pages that are following an order.
- Genie stops for the day after ₹50 of AI messages (`GENIE_RUPEES_PER_DAY`, counted in `budget.py`). `/mcp` has no such limit.
- Each reply leaves one line in the log, live too: `Genie replied: answered, 4 steps, ...` with its cost and time.
- Web app: `cd frontend`, `npm ci` once, then `npm run build` and reload http://localhost:8000. While changing it,
  `npm run dev` updates the page by itself at http://localhost:5173 (the app must be running too).
- Chat with Genie in the terminal, with the app running: `uv run python -m twiggy.genie_agent` (`--help` for options)
- Check both AI models, for a few paise: `uv run python -m evals.model_check`
- Evals, with the app running, about 4 minutes and ₹2: `uv run python -m evals.intents` (`--only 9,16`, or `--rescore
  <file>` for free). Don't make it faster: DeepSeek refuses above about 60 requests a minute and Gemini takes over.
- Test: `uv run pytest`. Against a running app, local or live: `uv run python -m evals.contract [address]`
