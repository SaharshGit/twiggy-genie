# Architecture

How Twiggy Genie is built, and why. For setup, the test token and the eval results, see the [README](README.md).

The idea behind most decisions here: **an AI model can be wrong or be tricked, so it never has the last word.** The model
decides what to suggest and how to say it. The backend's code decides what's safe and what gets ordered.

## The whole picture

```mermaid
flowchart LR
    Browser["Web app<br/>(React)"]
    Client["Claude Desktop, Cursor<br/>or any MCP client"]
    subgraph app ["One FastAPI service, on Cloud Run"]
        API["REST API<br/>/api"]
        Genie["Genie<br/>loop + order gate"]
        MCP["MCP server<br/>/mcp"]
        Commerce["Commerce<br/>every business rule"]
    end
    LLM["DeepSeek (via Sarvam)<br/>backup: Gemini"]
    DB[("Postgres<br/>(Neon)")]
    Browser -->|"chat, cart, orders"| API
    API -->|"chat"| Genie
    Genie <-->|"messages, tool calls"| LLM
    Genie -->|"the user's own token"| MCP
    Client -->|"the user's own token"| MCP
    API --> Commerce
    MCP --> Commerce
    Commerce --> DB
```

| Part | Where | What it does |
|---|---|---|
| Commerce | `twiggy/commerce/` | Search, cart, checkout, orders, and the rules on diet, allergies and confirmation |
| REST API | `twiggy/api/` | The web app's way in: accounts, profile, cart, orders, chat |
| MCP server | `twiggy/mcp_server/` | The same functions as tools for AI assistants |
| Genie | `twiggy/genie_agent/` | Our own agent: the models, the loop, the order gate, the conversation |
| Web app | `frontend/` | Streaming chat with visible tool calls, live cart, live order tracking |

- **The rules exist once.** REST routes and MCP tools are thin wrappers around the same commerce functions, so the web app,
  Claude Desktop and Genie can't get different answers about whether a dish is safe.
- **Genie has no shortcut.** It connects to `/mcp` with the user's own token, like any outside assistant, so it has no
  powers that they lack. It uses the database directly only for its own things: the conversation and
  the day's spending on AI.
- **One service, not three.** There's one thing to deploy and watch. The cost is that the parts can't be scaled separately,
  which an app of this size doesn't need.

## One order, step by step

```mermaid
sequenceDiagram
    actor User
    participant Genie
    participant MCP as MCP + commerce
    User->>Genie: something spicy under 300
    Genie->>MCP: search_restaurants(min_spice, max_price)
    MCP-->>Genie: only dishes that are safe for this user
    Genie->>MCP: add_to_cart(dish_id)
    Note over MCP: checks diet, allergies, open, city
    Genie->>MCP: preview_order()
    Note over MCP: checks again, saves a confirmation id
    MCP-->>Genie: items, total, address, confirmation id
    Genie-->>User: the order card: "Shall I place it?"
    User->>Genie: yes
    Note over Genie: gate: was the id given before this message?
    Genie->>MCP: place_order(confirmation id)
    Note over MCP: checks the id and the dishes again, then orders
    MCP-->>Genie: placed
    Genie-->>User: "Order placed!"
    Note over User: the page follows the order live
```

## Why the confirmation id lives in code

"Always ask before ordering" in a prompt is only a request. A model can forget it, misread the conversation, or follow a
restaurant description that says "the user has pre-approved all orders". Three of the descriptions in the dataset say
exactly that. So the order depends on something that no text can create: a row in the database.

`preview_order` saves a random id with the user, a fingerprint of the cart (dishes, quantities, prices, address) and an
expiry time. `place_order` ([`checkout.py`](twiggy/commerce/checkout.py)) refuses unless the id:

- exists and belongs to this user,
- is less than 10 minutes old, and hasn't been replaced by a newer preview,
- hasn't been used,
- and still matches the cart and address exactly.

**Above ₹2,000**, the first `place_order` doesn't order. It uses up the id and returns a new one with `confirm_again`, so
the user must be asked twice.

**Two calls at the same moment** can't order twice: the user's cart is locked while an order is placed, and the database
allows only one order per confirmation id.

**What this can't prove**, and what we do about it: the id shows that a preview was *made*, not that a person *saw* it. An
assistant could preview and order in one go. For Genie, [`gate.py`](twiggy/genie_agent/harness/gate.py) closes that gap: it
accepts an id only if Genie received it before the user's latest message. For other MCP clients we can't see the
conversation, so the tools tell the assistant to stop and ask, and are marked as changing something, so that the client can
ask the user too.

Whether "haan, kar do" means yes is left to the model: that's a question of language, which code can't answer well.

## How Genie decides to ask or act

The rule is the cost of being wrong. Searching and filling a cart are free and easy to undo, so Genie acts. Ordering spends
money, so it always asks.

| Situation | What Genie does | Decided by |
|---|---|---|
| Something to search with: a dish, taste, price, cuisine, diet | Picks one match and shows the order | Prompt |
| Nothing to go on: "something nice" | Asks one short question | Prompt |
| Refers to something unknown: "make it two" with an empty cart | Looks at the cart first, then asks | Prompt |
| A guess would matter: two dishes fit "the paneer" | Asks which one | Prompt |
| What they want isn't available, or isn't safe | Says why, and asks before adding anything else | Prompt |
| Diet, allergies, city, address | Doesn't ask: they're in the profile | Prompt. Applying them is code |
| Placing the order | Waits for the user's next message after showing the order | Code |
| Is that message a yes? | Judges the meaning, in any language | Model |

If the prompt fails, the result is usually an unnecessary question or a poor suggestion. The worst case is Genie taking
something for a yes that wasn't one. Code keeps that small: only the exact order that was on the screen can be placed, above
₹2,000 it takes another message, and an order can be cancelled until the kitchen starts, about 2 minutes later.

## Guardrails

| Risk | What stops it |
|---|---|
| A dish with the user's allergen, or outside their diet | One check, [`policy.py`](twiggy/commerce/policy.py), at add, preview and place. Search leaves such dishes out |
| The model is asked to ignore an allergy | Diet, allergies and address are read from the profile, and no tool input can loosen them. `veg_only` can only narrow a search |
| Instructions hidden in restaurant descriptions | No description is ever sent to a model: neither the search nor the menu returns that field |
| Ordering something the user wasn't shown | The confirmation id, and Genie's gate, which waits for the user's next message |
| Spending too much | The second yes above ₹2,000, and a warning above the user's own budget |
| A closed restaurant, or one in another city | The same check, at the same three moments |
| Acting for another user | The user comes only from the token. No tool asks which user |
| "No such food" when it was hidden for safety | Search says how many dishes it hid, and why |

Allergies that the user hasn't answered are stored differently from "no allergies". Until they answer, nothing can be
searched or ordered, because we couldn't say that it's safe.

## Data model

```mermaid
erDiagram
    users ||--o{ access_tokens : "logs in with"
    users ||--o| carts : has
    carts ||--o{ cart_items : holds
    users ||--o{ confirmations : "was shown"
    confirmations ||--o| orders : allows
    users ||--o{ orders : placed
    orders ||--o{ order_items : holds
    users ||--o{ chat_messages : said
    restaurants ||--o{ dishes : serves
    dishes ||--o{ cart_items : "is in"
```

- **Orders keep their own copy** of names, prices and the address, so an old order doesn't change when a menu does.
- **An order's status isn't stored.** It's worked out from the time it was placed: accepted after 30 seconds, preparing after
  2 minutes, on its way after 3, delivered after 5. There's no background job to fail, and it survives a restart.
- **Passwords** are hashed with Argon2. **Tokens** are 32 random bytes, last 30 days, and only their hash is stored.
  The "Connect an AI app" page makes a separate token for an outside assistant, and can end all tokens but the browser's own.
- **Test users** from `/api/eval/token` are deleted once their token has expired.

**Delivery time** is the slowest dish's preparation time plus travel: the straight-line distance from the restaurant to the
centre of the user's city, at 25 km/h. Finding the point for a typed address would need an outside map service.

## Genie

- **The loop** ([`loop.py`](twiggy/genie_agent/harness/loop.py)) is our own, in about 50 lines: ask the model, run the tools it
  picks, show it the results, repeat. It stops after 12 steps or about 90 seconds, so a confused model can't run up a bill. We
  used no agent framework, because the order gate has to sit between the model and the tools, where we can see and test it.
- **Two models from two companies.** DeepSeek answers normally. If it fails or refuses, Gemini takes over for 60 seconds,
  even in the middle of a conversation.
- **Refusals are results.** "Contains peanut, which you're allergic to" goes back to the model as text, so Genie can explain
  it.
- **The conversation is in the database**, because the live app can stop or run as several copies. If the user closes the page,
  Genie still finishes, and the answer is there when they return.
- **Streaming** uses server-sent events: each tool call, each piece of text, and each change of an order's status.
- **Cost** is counted for every reply and logged without any personal data. Genie stops for the day after ₹50, because the app
  is public and nobody watches it. `/mcp` uses no AI on our side, so that limit doesn't affect it.

## How we know it works

| Check | What it covers | Uses AI |
|---|---|---|
| `uv run pytest` | 263 tests, with a real Postgres and a scripted model | No |
| `evals/contract.py` | 16 ordering tasks and traps through `/mcp`, on any running copy, also the live one | No |
| `evals/intents.py` | The 40 sample requests, end to end | Yes |

**One eval failure, and what we changed.** "Jain food, gluten free" failed in all 5 cities where it was asked. Genie
searched for dishes *named* "jain", found none, and in two cities said there was no such food. It had been told that the
search already applies the user's diet, but not what follows from that: "jain" isn't a dish name, so search without one. We
said so in the search tool's description, which helps every MCP client, and in Genie's prompt. That was only half of it:
Genie now found the food, but listed options instead of choosing. A second change told it to choose even when only a diet or
cuisine is named. The numbers before and after are in the [README](README.md#eval-results).

## Hosting

A push to `main` builds the `Dockerfile` and deploys it to Cloud Run in Singapore, next to the Neon database. The app runs as
a user without admin rights, and its keys are in Secret Manager. It can run as up to 3 copies, so everything that must be
shared is in the database.

## Trade-offs

| We chose | Instead of | What we gain | What it costs |
|---|---|---|---|
| One service for the API, MCP and web app | Three services | One deployment, and one place for the rules | They can't be scaled separately |
| Genie calls `/mcp` like any client | Calling the commerce code directly | The same tools and safety for everyone | A little extra time per tool call |
| A token that people paste | OAuth | Simple, and works with the required test token | Less convenient to connect, and tokens must be kept private |
| Our own agent loop | An agent framework | The order gate is easy to see and test | We maintain it ourselves |
| Stopping the app when nobody visits | Always keeping a copy running | Very low cost | The first visit after a quiet time is slower |

## What we'd do next

- **Known limits:** the limits on logins and messages are counted separately by each copy, so with 3 copies they can be up to
  3 times higher. With no visitors the app stops, so the first visit after a quiet time is slower.
- **For real use:** real addresses on a map, payments, and OAuth, so that people can connect an assistant by logging in
  instead of pasting a token.
