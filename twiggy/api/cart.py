"""The logged-in user's own cart. The logic is in twiggy/commerce/cart.py."""

from fastapi import APIRouter
from pydantic import BaseModel

from twiggy.api.deps import CurrentUser, Db
from twiggy.commerce import cart
from twiggy.commerce.cart import CartView, Quantity, QuantityOrZero

router = APIRouter(prefix="/cart", tags=["cart"])


class AddDish(BaseModel):
    dish_id: str
    quantity: Quantity = 1


class ChangeQuantity(BaseModel):
    quantity: QuantityOrZero


@router.get("")
async def view(db: Db, user: CurrentUser) -> CartView:
    return await cart.view_cart(db, user)


@router.post("/items")
async def add(db: Db, user: CurrentUser, body: AddDish) -> CartView:
    """Add a dish. If it's already in the cart, this adds more of it."""
    return await cart.add_to_cart(db, user, body.dish_id, body.quantity)


@router.patch("/items/{dish_id}")
async def change(db: Db, user: CurrentUser, dish_id: str, body: ChangeQuantity) -> CartView:
    """Set the quantity of a dish in the cart. 0 removes it."""
    return await cart.set_quantity(db, user, dish_id, body.quantity)


@router.delete("")
async def empty(db: Db, user: CurrentUser) -> CartView:
    return await cart.empty_cart(db, user)
