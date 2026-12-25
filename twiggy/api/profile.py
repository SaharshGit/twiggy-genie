"""The logged-in user's own profile. The logic is in twiggy/commerce/profile.py."""

from fastapi import APIRouter

from twiggy.api.deps import CurrentUser, Db
from twiggy.commerce import profile
from twiggy.commerce.profile import Profile, ProfileUpdate

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("")
async def read(user: CurrentUser) -> Profile:
    return profile.get_profile(user)


@router.patch("")
async def update(db: Db, user: CurrentUser, changes: ProfileUpdate) -> Profile:
    """Change some answers. Anything you leave out stays as it is."""
    return await profile.update_profile(db, user, changes)
