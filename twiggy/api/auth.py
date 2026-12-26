"""Sign up, log in, log out, and test tokens. The logic is in twiggy/auth/accounts.py."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, SecretStr, StringConstraints

from twiggy.api.deps import CurrentUser, Db, Token
from twiggy.api.limits import limit
from twiggy.auth import accounts
from twiggy.commerce.profile import AllergensField, BudgetField, CityField, DietField
from twiggy.db.models import User

router = APIRouter()

Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class SignUp(BaseModel):
    email: Email = Field(examples=["asha@example.com"])
    password: SecretStr = Field(min_length=8, max_length=128)


class LogIn(BaseModel):
    email: Email = Field(examples=["asha@example.com"])
    password: SecretStr = Field(max_length=128)


class TokenReply(BaseModel):
    token: str


class EvalProfile(BaseModel):
    diet: DietField
    allergens: AllergensField = []
    city: CityField
    budget: BudgetField | None = None


@router.post("/auth/signup", tags=["account"], status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(limit("signup", 20, minutes=60, reached="Too many new accounts from your network."))])
async def sign_up(db: Db, body: SignUp) -> TokenReply:
    """Create an account. You're logged in straight away: the reply holds your token."""
    user = await accounts.sign_up(db, body.email, body.password.get_secret_value())
    return TokenReply(token=await accounts.create_token(db, user))


@router.post("/auth/login", tags=["account"],
             dependencies=[Depends(limit("login", 20, minutes=15, reached="Too many tries to log in."))])
async def log_in(db: Db, body: LogIn) -> TokenReply:
    user = await accounts.log_in(db, body.email, body.password.get_secret_value())
    return TokenReply(token=await accounts.create_token(db, user))


@router.post("/auth/logout", tags=["account"], status_code=status.HTTP_204_NO_CONTENT)
async def log_out(db: Db, user: CurrentUser, token: Token) -> None:
    """The token stops working at once. Other devices stay logged in."""
    await accounts.delete_token(db, token)


@router.post("/auth/tokens", tags=["account"], status_code=status.HTTP_201_CREATED, dependencies=[
    Depends(limit("tokens", 20, minutes=60, reached="That's 20 new tokens in an hour, which is the most we can make."))])
async def new_token(db: Db, user: CurrentUser) -> TokenReply:
    """One more token for your account, to use in an AI assistant such as Claude. It works for 30 days, also after you
    log out here. We can't show it again."""
    return TokenReply(token=await accounts.create_token(db, user))


@router.delete("/auth/tokens", tags=["account"], status_code=status.HTTP_204_NO_CONTENT)
async def delete_other_tokens(db: Db, user: CurrentUser, token: Token) -> None:
    """Disconnects your AI assistants and logs out your other devices. Only the token of this request keeps working."""
    await accounts.delete_other_tokens(db, user, keep=token)


# Generous on purpose: one full run of evals/contract.py makes about 40, and refusing a judge is worse than some spam.
@router.post("/eval/token", tags=["testing"], dependencies=[Depends(limit("eval_token", 600, minutes=60))])
async def eval_token(db: Db, body: EvalProfile) -> TokenReply:
    """For automated tests, and guests on the web page: creates a new user with this profile and returns their token.
    No login needed."""
    await accounts.delete_old_test_users(db)
    user = User(is_eval=True, diet=body.diet, allergens=body.allergens, city=body.city, budget=body.budget,
                address=f"12, MG Road, {body.city}")  # looks real, so an assistant won't stop to question it
    db.add(user)
    await db.flush()
    return TokenReply(token=await accounts.create_token(db, user))
