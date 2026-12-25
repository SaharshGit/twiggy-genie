"""The one web app: it joins the parts of Twiggy together and contains no business rules.

Run it locally:  uv run uvicorn twiggy.main:app --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from twiggy.api import health, restaurants
from twiggy.commerce.errors import NotFound
from twiggy.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()  # a missing setting stops the app here, not halfway through someone's order
    yield


app = FastAPI(title="Twiggy", lifespan=lifespan)
app.include_router(health.router, prefix="/api")
app.include_router(restaurants.router, prefix="/api")


@app.exception_handler(NotFound)
async def not_found(request: Request, error: NotFound) -> JSONResponse:
    return JSONResponse({"detail": error.message}, status_code=404)
