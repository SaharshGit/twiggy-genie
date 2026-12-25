"""Things the routes are given automatically (FastAPI calls these "dependencies")."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.auth import accounts
from twiggy.db.models import User
from twiggy.db.session import session


async def get_db() -> AsyncIterator[AsyncSession]:
    async with session() as db:
        yield db


# scope="function" saves to the database BEFORE the reply is sent. FastAPI's default is after, which would let
# someone receive a token that doesn't work yet, or a "saved" that then fails.
Db = Annotated[AsyncSession, Depends(get_db, scope="function")]

# Adds the "Authorize" button to /docs. We raise the 401 ourselves, below.
_bearer = HTTPBearer(auto_error=False, description="The token from sign-up, login or /api/eval/token")


async def get_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in.", {"WWW-Authenticate": "Bearer"})
    return credentials.credentials


Token = Annotated[str, Depends(get_token)]


async def current_user(db: Db, token: Token) -> User:
    user = await accounts.user_for_token(db, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This token is wrong or has expired. Please log in again.",
                            {"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(current_user)]
