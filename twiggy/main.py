"""The one web app: it joins the parts of Twiggy together and contains no business rules.

Run it locally:  uv run uvicorn twiggy.main:app --reload
"""

from fastapi import FastAPI

from twiggy.api import health

app = FastAPI(title="Twiggy")
app.include_router(health.router, prefix="/api")
