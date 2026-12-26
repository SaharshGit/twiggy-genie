"""Remembers each user's conversation, in the database: the live app can stop when it's quiet, or run as several copies.

The models remember nothing themselves, so the conversation is sent to them again with every message.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.models import Chat, ChatMessage
from twiggy.errors import NotAllowed
from twiggy.genie_agent.llm.models import Message

REMEMBERED = 60  # messages, tool calls and results included: about 10 to 15 turns
LONGEST_TURN = timedelta(minutes=3)  # after this, a turn that never ended (the app was stopped) no longer blocks


async def start_turn(db: AsyncSession, user_id: uuid.UUID) -> None:
    """One reply at a time: two at once would change the same cart and mix up the conversation."""
    now = datetime.now(timezone.utc)
    claim = insert(Chat).values(user_id=user_id, busy_until=now + LONGEST_TURN)
    claimed = await db.scalar(claim.on_conflict_do_update(
        index_elements=["user_id"], set_={"busy_until": claim.excluded.busy_until},
        where=or_(Chat.busy_until.is_(None), Chat.busy_until < now)).returning(Chat.user_id))
    if claimed is None:
        raise NotAllowed("I'm still answering your last message. One moment, please.")


async def is_answering(db: AsyncSession, user_id: uuid.UUID) -> bool:
    busy_until = await db.scalar(select(Chat.busy_until).where(Chat.user_id == user_id))
    return busy_until is not None and busy_until > datetime.now(timezone.utc)


async def end_turn(db: AsyncSession, user_id: uuid.UUID, new_messages: list[Message]) -> None:
    db.add_all([ChatMessage(user_id=user_id, message=message) for message in _without_cut_off_step(new_messages)])
    await db.execute(update(Chat).where(Chat.user_id == user_id).values(busy_until=None))


async def load(db: AsyncSession, user_id: uuid.UUID) -> list[Message]:
    """The latest messages, oldest first, starting with something the user said."""
    newest_first = await db.scalars(select(ChatMessage.message).where(ChatMessage.user_id == user_id)
                                    .order_by(ChatMessage.id.desc()).limit(REMEMBERED))
    messages = list(newest_first)[::-1]
    # Never start halfway through a turn: the models refuse a tool result whose call is missing.
    start = next((n for n, message in enumerate(messages) if message["role"] == "user"), len(messages))
    return messages[start:]


async def clear(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Start a new conversation. The cart and orders stay."""
    await start_turn(db, user_id)
    await db.execute(delete(ChatMessage).where(ChatMessage.user_id == user_id))
    await end_turn(db, user_id, [])


def _without_cut_off_step(messages: list[Message]) -> list[Message]:
    """If the turn was stopped between a tool call and its result, leave that step out, for the same reason."""
    for n in range(len(messages) - 1, -1, -1):
        if calls := messages[n].get("tool_calls"):
            answered = sum(message["role"] == "tool" for message in messages[n + 1:])
            return messages if answered >= len(calls) else messages[:n]
    return messages
