"""Limits on the requests that anyone can make without a token, so nobody can guess passwords or flood the database.

The counts are kept in memory, so a refused request costs almost nothing. Each running copy of the app counts for
itself, so with 3 copies the real limit can be up to 3 times higher. /mcp has no limit here: it needs a token.
"""

import logging
import time
from collections import OrderedDict

from fastapi import HTTPException, Request, status

log = logging.getLogger("uvicorn.error")

MAX_REMEMBERED = 10_000  # so that a flood from many addresses can't fill the memory

_counts: OrderedDict[tuple[str, str], tuple[float, int]] = OrderedDict()  # (rule, address) -> (window's end, requests)


def caller_address(request: Request) -> str:
    """On Cloud Run every connection comes from Google's proxy, which adds the caller's address to the END of this
    header. Anything before it was sent by the caller, who could have made it up to escape the limit."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def limit(rule: str, requests: int, minutes: int):
    """`dependencies=[Depends(limit("login", 20, minutes=15))]` on a route allows 20 per address, then replies 429."""

    async def check(request: Request) -> None:
        now = time.monotonic()
        key = (rule, caller_address(request))
        ends, count = _counts.get(key, (0.0, 0))
        if now >= ends:  # first request, or the last window is over
            _counts.pop(key, None)  # so that it goes to the end, as the newest
            ends, count = now + minutes * 60, 0
        if count >= requests:
            wait = int(ends - now) + 1
            log.warning("Limit reached: %s from %s", *key)
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                f"Too many requests. Please try again in {wait // 60 + 1} minutes.",
                                {"Retry-After": str(wait)})
        _counts[key] = (ends, count + 1)
        if len(_counts) > MAX_REMEMBERED:
            _counts.popitem(last=False)  # forget the oldest

    return check


def reset() -> None:
    """For tests, which all come from one address."""
    _counts.clear()
