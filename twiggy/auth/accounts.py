"""Accounts and tokens: who someone is. What they eat and where they live is in commerce/profile.py.

A token is a long random text that stands for one user. The database keeps only its hash, so a leaked database
wouldn't contain a single usable token.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.auth.passwords import hash_password, password_matches
from twiggy.db.models import AccessToken, User
from twiggy.errors import EmailTaken, WrongLogin

TOKEN_LIFETIME = timedelta(days=30)


def _hash_token(token: str) -> str:
    # A fast hash is fine here, unlike for passwords: nobody can guess 32 random bytes.
    return hashlib.sha256(token.encode()).hexdigest()


async def create_token(db: AsyncSession, user: User) -> str:
    """The only moment the real token exists on our side: it's returned and not kept."""
    token = "tw_" + secrets.token_urlsafe(32)
    db.add(AccessToken(token_hash=_hash_token(token), user_id=user.id,
                       expires_at=datetime.now(timezone.utc) + TOKEN_LIFETIME))
    await db.flush()
    return token


async def user_for_token(db: AsyncSession, token: str) -> User | None:
    return await db.scalar(select(User).join(AccessToken, AccessToken.user_id == User.id).where(
        AccessToken.token_hash == _hash_token(token), AccessToken.expires_at > datetime.now(timezone.utc)))


async def delete_token(db: AsyncSession, token: str) -> None:
    await db.execute(delete(AccessToken).where(AccessToken.token_hash == _hash_token(token)))


async def delete_other_tokens(db: AsyncSession, user: User, keep: str) -> None:
    await db.execute(delete(AccessToken).where(AccessToken.user_id == user.id,
                                               AccessToken.token_hash != _hash_token(keep)))


async def delete_old_test_users(db: AsyncSession) -> None:
    """Removes test users whose tokens have all expired, with their carts and orders. Real users are never touched.

    Runs whenever a new test user is made, so it needs no timer. A few at a time, to keep that request quick.
    """
    still_valid = select(AccessToken.user_id).where(
        AccessToken.user_id == User.id, AccessToken.expires_at > datetime.now(timezone.utc)).exists()
    # skip_locked: two requests cleaning up at the same moment take different users instead of waiting.
    old = select(User.id).where(User.is_eval, ~still_valid).limit(50).with_for_update(skip_locked=True)
    ids = (await db.scalars(old)).all()
    if ids:
        await db.execute(delete(User).where(User.id.in_(ids)))


async def sign_up(db: AsyncSession, email: str, password: str) -> User:
    user = User(email=email, password_hash=await hash_password(password))
    try:
        async with db.begin_nested():
            db.add(user)
    except IntegrityError:  # the database's own check, so two sign-ups at the same moment can't both succeed
        raise EmailTaken("This email already has an account. Please log in.") from None
    return user


async def log_in(db: AsyncSession, email: str, password: str) -> User:
    user = await db.scalar(select(User).where(User.email == email))
    if not await password_matches(password, user.password_hash if user else None):
        raise WrongLogin("Wrong email or password.")
    return user
