"""Password hashing with Argon2, which is slow on purpose: stolen hashes take very long to guess."""

from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi.concurrency import run_in_threadpool

# OWASP's low-memory setting (19 MB per hash), so several logins at once fit in a small server.
_hasher = PasswordHasher(memory_cost=19 * 1024, time_cost=2, parallelism=1)
_NO_USER_HASH = _hasher.hash("no such user")
_at_once = BoundedSemaphore(4)  # the others wait: 40 at once would need more memory than the live server has


async def _in_a_thread(work, *args):
    def run():
        with _at_once:
            return work(*args)

    return await run_in_threadpool(run)  # a thread, so other requests aren't held up


async def hash_password(password: str) -> str:
    return await _in_a_thread(_hasher.hash, password)


async def password_matches(password: str, saved_hash: str | None) -> bool:
    """With no saved hash we still do the work, so the reply time doesn't reveal whether an email has an account."""
    try:
        await _in_a_thread(_hasher.verify, saved_hash or _NO_USER_HASH, password)
    except VerifyMismatchError:
        return False
    return saved_hash is not None
