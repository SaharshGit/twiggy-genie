"""The one web app: it joins the parts of Twiggy together and contains no business rules.

Run it locally:  uv run uvicorn twiggy.main:app --reload
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.routing import Route

from twiggy.api import auth, cart, chat, health, orders, profile, restaurants
from twiggy.config import get_settings
from twiggy.errors import EmailTaken, LimitReached, NotAllowed, NotFound, ProfileIncomplete, TwiggyError, WrongLogin
from twiggy.mcp_server.server import McpEndpoint
from twiggy.web import add_web_app

mcp_endpoint = McpEndpoint()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()  # a missing setting stops the app here, not halfway through someone's order
    async with mcp_endpoint.lifespan(app):
        yield


app = FastAPI(title="Twiggy", lifespan=lifespan)
for part in (health, auth, profile, restaurants, cart, orders, chat):
    app.include_router(part.router, prefix="/api")
for path in ("/mcp", "/mcp/"):
    app.router.routes.append(Route(path, endpoint=mcp_endpoint))
add_web_app(app)

HTTP_STATUS = {NotFound: 404, NotAllowed: 409, ProfileIncomplete: 409, EmailTaken: 409, WrongLogin: 401,
               LimitReached: 429}


@app.exception_handler(TwiggyError)
async def explain(request: Request, error: TwiggyError) -> JSONResponse:
    headers = {"Retry-After": str(error.seconds)} if isinstance(error, LimitReached) else None
    return JSONResponse({"detail": error.message}, status_code=HTTP_STATUS.get(type(error), 400), headers=headers)


@app.exception_handler(RequestValidationError)
async def explain_wrong_input(request: Request, error: RequestValidationError) -> Response:
    """Like FastAPI's own reply, but without repeating the input: that crashes if it holds half of a broken emoji."""
    problems = [{key: problem[key] for key in ("type", "loc", "msg")} for problem in error.errors()]
    return Response(json.dumps({"detail": problems}), status_code=422, media_type="application/json")
