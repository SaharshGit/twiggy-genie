"""GET /api/health: is the app running?

It doesn't touch the database, so an uptime check can call it often without keeping the database awake.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: Literal["ok"]


@router.get("/health")
async def health() -> Health:
    return Health(status="ok")
