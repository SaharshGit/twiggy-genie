"""The most that Genie may spend on the AI models in one day, for all users together.

Anyone can open the site, and nobody watches it, so this keeps one person from using up the credit. The day's total is
in the database, because the live app can stop, or run as several copies. A turn that has started is always finished,
so the total can end slightly above the limit.
"""

import logging
from datetime import datetime, time, timedelta, timezone

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.config import get_settings
from twiggy.db.models import GenieDay
from twiggy.errors import LimitReached

log = logging.getLogger("uvicorn.error")

INDIA = timezone(timedelta(hours=5, minutes=30))


def now() -> datetime:
    return datetime.now(INDIA)


async def check(db: AsyncSession) -> None:
    """Raises LimitReached if today's money is spent."""
    moment = now()
    today = await db.get(GenieDay, moment.date())
    if today is None or today.rupees < get_settings().genie_rupees_per_day:
        return
    log.warning("Genie reached the daily limit: ₹%.2f in %s replies", today.rupees, today.replies)
    midnight = datetime.combine(moment.date() + timedelta(days=1), time(), INDIA)
    raise LimitReached("Genie has reached today's limit for AI messages.", (midnight - moment).total_seconds(),
                       "Until then you can still change your cart and follow your order.")


async def add(db: AsyncSession, rupees: float) -> None:
    new = insert(GenieDay).values(day=now().date(), rupees=rupees, replies=1)
    await db.execute(new.on_conflict_do_update(index_elements=["day"], set_={
        "rupees": GenieDay.rupees + new.excluded.rupees, "replies": GenieDay.replies + 1}))
