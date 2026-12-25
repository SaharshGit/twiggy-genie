"""Things the routes are given automatically (FastAPI calls these "dependencies")."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.session import session


async def get_db() -> AsyncIterator[AsyncSession]:
    async with session() as db:
        yield db


Db = Annotated[AsyncSession, Depends(get_db)]
