"""The one web app: it joins the parts of Twiggy together and contains no business rules.

Run it locally:  uv run uvicorn twiggy.main:app --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from twiggy.api import auth, cart, health, orders, profile, restaurants
from twiggy.config import get_settings
from twiggy.errors import EmailTaken, NotAllowed, NotFound, ProfileIncomplete, TwiggyError, WrongLogin


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()  # a missing setting stops the app here, not halfway through someone's order
    yield


app = FastAPI(title="Twiggy", lifespan=lifespan)
for part in (health, auth, profile, restaurants, cart, orders):
    app.include_router(part.router, prefix="/api")

HTTP_STATUS = {NotFound: 404, NotAllowed: 409, ProfileIncomplete: 409, EmailTaken: 409, WrongLogin: 401}


@app.exception_handler(TwiggyError)
async def explain(request: Request, error: TwiggyError) -> JSONResponse:
    return JSONResponse({"detail": error.message}, status_code=HTTP_STATUS.get(type(error), 400))
