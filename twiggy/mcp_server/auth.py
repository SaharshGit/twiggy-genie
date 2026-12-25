"""Who is calling? The same tokens as the API, checked on every request before any tool runs."""

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.auth import accounts
from twiggy.db.models import User
from twiggy.db.session import session
from twiggy.errors import TwiggyError


class TwiggyTokens(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        async with session() as db:
            user = await accounts.user_for_token(db, token)
        return AccessToken(token=token, client_id=str(user.id), scopes=[]) if user else None  # None: 401


@asynccontextmanager
async def caller() -> AsyncIterator[tuple[AsyncSession, User]]:
    """`async with caller() as (db, user):` for the body of a tool.

    The user comes only from the token, so no tool has a "which user?" input that an assistant could fill in wrongly.
    Changes are saved when the block ends, and nothing is saved if it fails. A refusal, such as an allergen, becomes
    a tool error with our message, which the assistant can read and explain.
    """
    try:
        async with session() as db:
            user = await db.get(User, uuid.UUID(get_access_token().client_id))
            yield db, user
    except TwiggyError as error:
        raise ToolError(error.message, log_level=logging.INFO) from error
