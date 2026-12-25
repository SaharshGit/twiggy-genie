"""The cart: add, change, remove, view. One cart per user, with dishes from one restaurant at a time.

Every dish goes through policy.py before it gets in, so an unsafe one is refused even if its id is sent directly.
Every change locks the user's cart first: an assistant may send several changes at the same moment.
"""

from typing import Annotated

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from twiggy.commerce import policy
from twiggy.commerce.eta import CITY_CENTRES, Point, distance_km, travel_minutes
from twiggy.commerce.profile import require_food_profile
from twiggy.db.models import Cart, CartItem, Dish, User
from twiggy.errors import NotAllowed, NotFound

MAX_QUANTITY = 50  # of one dish
Quantity = Annotated[int, Field(ge=1, le=MAX_QUANTITY)]
QuantityOrZero = Annotated[int, Field(ge=0, le=MAX_QUANTITY, description="The new quantity. 0 removes the dish.")]


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    blocked_because: list[str]  # normally empty; filled if the profile or restaurant changed after it was added


class CartView(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartLine]
    total: int  # rupees. The dishes only: Twiggy adds no fees
    eta_minutes: int | None  # the slowest dish's prep time, plus travel


def describe(user: User, cart: Cart | None) -> CartView:
    if cart is None or not cart.items:
        return CartView(restaurant_id=None, restaurant_name=None, items=[], total=0, eta_minutes=None)
    restaurant = cart.items[0].dish.restaurant
    lines = [CartLine(dish_id=item.dish_id, name=item.dish.name, quantity=item.quantity, unit_price=item.dish.price,
                      line_total=item.dish.price * item.quantity,
                      blocked_because=policy.problems(user, restaurant, item.dish)) for item in cart.items]
    eta = None
    if restaurant.city == user.city:
        km = distance_km(Point(restaurant.lat, restaurant.lng), CITY_CENTRES[user.city])
        eta = max(item.dish.prep_minutes for item in cart.items) + travel_minutes(km)
    return CartView(restaurant_id=restaurant.id, restaurant_name=restaurant.name, items=lines,
                    total=sum(line.line_total for line in lines), eta_minutes=eta)


_WITH_DISHES = selectinload(Cart.items).joinedload(CartItem.dish).joinedload(Dish.restaurant)


async def locked_cart(db: AsyncSession, user: User) -> Cart:
    """The user's cart, created if needed. Other changes to it wait until this one is saved."""
    await db.execute(insert(Cart).values(user_id=user.id).on_conflict_do_nothing(index_elements=["user_id"]))
    return await db.scalar(select(Cart).where(Cart.user_id == user.id).with_for_update().options(_WITH_DISHES)
                           .execution_options(populate_existing=True))


async def _set(db: AsyncSession, user: User, cart: Cart, dish: Dish, quantity: int) -> None:
    """The only way a dish gets into a cart or its quantity goes up, so every rule is checked here."""
    if reasons := policy.problems(user, dish.restaurant, dish):
        raise NotAllowed(f"{dish.name} ({dish.id}) can't be added: {'; '.join(reasons)}.")
    if cart.items and (current := cart.items[0].dish.restaurant).id != dish.restaurant_id:
        raise NotAllowed(f"Your cart has dishes from {current.name}, and one order can only come from one restaurant. "
                         f"Empty the cart first to order from {dish.restaurant.name}.")
    if not 1 <= quantity <= MAX_QUANTITY:
        raise NotAllowed(f"You can order between 1 and {MAX_QUANTITY} of one dish.")
    item = next((item for item in cart.items if item.dish_id == dish.id), None)
    if item:
        item.quantity = quantity
    else:
        cart.items.append(CartItem(dish_id=dish.id, dish=dish, quantity=quantity))
    await db.flush()


async def view_cart(db: AsyncSession, user: User) -> CartView:
    return describe(user, await db.scalar(select(Cart).where(Cart.user_id == user.id).options(_WITH_DISHES)))


async def add_to_cart(db: AsyncSession, user: User, dish_id: str, quantity: int = 1) -> CartView:
    """Adds to what's already there: adding 1 twice makes 2."""
    require_food_profile(user)
    dish = await db.get(Dish, dish_id, options=[joinedload(Dish.restaurant)])
    if dish is None:
        raise NotFound(f"There is no dish with id {dish_id}.")
    if quantity < 1:
        raise NotAllowed("Add at least 1.")
    cart = await locked_cart(db, user)
    already = next((item.quantity for item in cart.items if item.dish_id == dish_id), 0)
    await _set(db, user, cart, dish, already + quantity)
    return describe(user, cart)


async def set_quantity(db: AsyncSession, user: User, dish_id: str, quantity: int) -> CartView:
    """Changes a dish that's already in the cart. 0 removes it, which is always allowed."""
    cart = await locked_cart(db, user)
    item = next((item for item in cart.items if item.dish_id == dish_id), None)
    if item is None:
        raise NotFound(f"Dish {dish_id} isn't in your cart.")
    if quantity == 0:
        cart.items.remove(item)
        await db.flush()
    else:
        await _set(db, user, cart, item.dish, quantity)
    return describe(user, cart)


async def empty_cart(db: AsyncSession, user: User) -> CartView:
    cart = await locked_cart(db, user)
    cart.items.clear()
    await db.flush()
    return describe(user, cart)
