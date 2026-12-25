"""A user's food profile: city, diet, allergens, address and budget.

Empty means "not answered yet", never "no allergies": we can't keep someone safe without knowing.
"""

import re
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce.eta import City
from twiggy.db.models import Diet, User
from twiggy.errors import ProfileIncomplete


class Allergen(StrEnum):
    """The allergens dishes are labelled with."""

    DAIRY = "dairy"
    EGG = "egg"
    GLUTEN = "gluten"
    PEANUT = "peanut"
    SHELLFISH = "shellfish"
    SOY = "soy"
    TREE_NUT = "tree_nut"


# Other words people use. "nuts" is unclear, so it means both kinds: the safe reading.
_OTHER_WORDS = {
    "milk": ["dairy"], "lactose": ["dairy"], "eggs": ["egg"], "wheat": ["gluten"], "peanuts": ["peanut"],
    "groundnut": ["peanut"], "groundnuts": ["peanut"], "nut": ["peanut", "tree_nut"], "nuts": ["peanut", "tree_nut"],
    "tree_nuts": ["tree_nut"], "treenut": ["tree_nut"], "treenuts": ["tree_nut"], "soya": ["soy"],
    "prawn": ["shellfish"], "prawns": ["shellfish"], "shrimp": ["shellfish"], "crab": ["shellfish"],
}


def _tidy_allergens(value: Any) -> Any:
    """'Tree Nuts' -> 'tree_nut'. A word we don't know is refused later, never dropped: that would be unsafe."""
    if not isinstance(value, list) or not all(isinstance(word, str) for word in value):
        return value
    found: list[str] = []
    for word in value:
        word = re.sub(r"[\s-]+", "_", word.strip().lower())
        found += _OTHER_WORDS.get(word, [word])
    return sorted(set(found))


def _lower(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


def _title(value: Any) -> Any:
    return value.strip().title() if isinstance(value, str) else value


CityField = Annotated[City, BeforeValidator(_title)]
DietField = Annotated[Diet, BeforeValidator(_lower)]
AllergensField = Annotated[list[Allergen], BeforeValidator(_tidy_allergens)]
AddressField = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)]
BudgetField = Annotated[int, Field(gt=0, le=100_000, description="Usual limit for one order, in rupees")]


class ProfileUpdate(BaseModel):
    """Send only what should change."""

    model_config = ConfigDict(extra="forbid")

    city: CityField | None = None
    diet: DietField | None = None
    allergens: AllergensField | None = Field(None, description="Send an empty list for no allergies")
    address: AddressField | None = None
    budget: BudgetField | None = Field(None, description="Send null to remove it")

    @model_validator(mode="after")
    def _answers_cant_be_removed(self) -> "ProfileUpdate":
        for field in self.model_fields_set - {"budget"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} can be changed but not removed")
        return self


class Profile(BaseModel):
    email: str | None
    city: City | None
    diet: Diet | None
    allergens: list[Allergen] | None
    address: str | None
    budget: int | None
    missing: list[str]  # what we still need before this user can search and order


def missing_answers(user: User) -> list[str]:
    return [field for field in ("city", "diet", "allergens") if getattr(user, field) is None]


def require_food_profile(user: User) -> None:
    """Call before anything that depends on what a user can eat or where they are."""
    if missing := missing_answers(user):
        raise ProfileIncomplete(f"Please finish your Twiggy profile first. Missing: {', '.join(missing)}.")


def get_profile(user: User) -> Profile:
    missing = missing_answers(user) + ([] if user.address else ["address"])
    return Profile(email=user.email, city=user.city, diet=user.diet, allergens=user.allergens, address=user.address,
                   budget=user.budget, missing=missing)


async def update_profile(db: AsyncSession, user: User, changes: ProfileUpdate) -> Profile:
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await db.flush()
    return get_profile(user)
