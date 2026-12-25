"""Preview, then place. Nothing is ever ordered without a preview that the user could see first.

    preview_order  -> shows exactly what would be ordered, and creates a confirmation id for it
    place_order    -> needs that id, and orders exactly what was previewed or nothing at all

The id is checked here, against the database, and not by the AI: a model can be talked into skipping a step, but it
can't invent an id that this file accepts. An id is refused if it's unknown, someone else's, expired, already used
or replaced by a newer preview, or if the cart or address has changed since.

Above ₹2,000, the first place_order doesn't order. It returns a second id, so the user is asked once more.
"""

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce.cart import CartLine, CartView, describe, locked_cart
from twiggy.db.models import Confirmation, Order, OrderItem, User
from twiggy.errors import NotAllowed, ProfileIncomplete

CONFIRMATION_LIFETIME = timedelta(minutes=10)
SECOND_YES_ABOVE = 2000  # rupees


class Preview(BaseModel):
    """Nothing has been ordered yet. Show this to the user and wait for their yes."""

    confirmation_id: str
    expires_at: datetime
    restaurant_name: str
    items: list[CartLine]
    total: int
    address: str
    eta_minutes: int
    warnings: list[str]  # tell the user about these before they say yes
    needs_second_yes: bool  # above ₹2,000: place_order will ask once more before it orders


class PlacedOrder(BaseModel):
    order_id: str
    restaurant_name: str
    items: list[CartLine]
    total: int
    address: str
    eta_minutes: int


class PlaceResult(BaseModel):
    status: Literal["placed", "confirm_again"]
    message: str
    order: PlacedOrder | None = None  # only when placed
    confirmation_id: str | None = None  # only when confirm_again: the id to use after the user's second yes


def _fingerprint(cart: CartView, address: str) -> str:
    """Changes if anything the user agreed to changes: a dish, a quantity, a price or the address."""
    agreed = [sorted((line.dish_id, line.quantity, line.unit_price) for line in cart.items), address]
    return hashlib.sha256(json.dumps(agreed).encode()).hexdigest()


def _require_orderable(user: User, cart: CartView) -> None:
    """Checked at the preview and again when placing, because the profile or restaurant may have changed."""
    if not cart.items:
        raise NotAllowed("Your cart is empty.")
    if blocked := [f"{line.name} ({line.dish_id}): {'; '.join(line.blocked_because)}"
                   for line in cart.items if line.blocked_because]:
        raise NotAllowed(f"This cart can't be ordered. {'. '.join(blocked)}. Remove these dishes first.")
    if not user.address:
        raise ProfileIncomplete("Please add a delivery address to your Twiggy profile first.")


async def _new_confirmation(db: AsyncSession, user: User, cart: CartView, needs_second_yes: bool) -> Confirmation:
    now = datetime.now(timezone.utc)
    # Only the newest preview counts, so an older one can't be used by mistake.
    await db.execute(update(Confirmation).values(expires_at=now).where(
        Confirmation.user_id == user.id, Confirmation.used_at.is_(None), Confirmation.expires_at > now))
    confirmation = Confirmation(id="cf_" + secrets.token_urlsafe(16), user_id=user.id, total=cart.total,
                                cart_fingerprint=_fingerprint(cart, user.address), needs_second_yes=needs_second_yes,
                                expires_at=now + CONFIRMATION_LIFETIME)
    db.add(confirmation)
    await db.flush()
    return confirmation


async def preview_order(db: AsyncSession, user: User) -> Preview:
    cart = describe(user, await locked_cart(db, user))
    _require_orderable(user, cart)
    warnings = []
    if user.budget is not None and cart.total > user.budget:
        warnings.append(f"This is ₹{cart.total - user.budget} over your usual budget of ₹{user.budget}.")
    needs_second_yes = cart.total > SECOND_YES_ABOVE
    if needs_second_yes:
        warnings.append(f"This is above ₹{SECOND_YES_ABOVE}, so you'll be asked to confirm twice.")
    confirmation = await _new_confirmation(db, user, cart, needs_second_yes)
    return Preview(confirmation_id=confirmation.id, expires_at=confirmation.expires_at,
                   restaurant_name=cart.restaurant_name, items=cart.items, total=cart.total, address=user.address,
                   eta_minutes=cart.eta_minutes, warnings=warnings, needs_second_yes=needs_second_yes)


async def place_order(db: AsyncSession, user: User, confirmation_id: str) -> PlaceResult:
    # The lock makes a second place_order for this user wait here until the first one is finished and saved.
    saved_cart = await locked_cart(db, user)
    confirmation = await db.scalar(
        select(Confirmation).where(Confirmation.id == confirmation_id, Confirmation.user_id == user.id)
        .execution_options(populate_existing=True))
    if confirmation is None:
        raise NotAllowed("This confirmation id isn't valid. Preview the order first.")
    if confirmation.used_at:
        raise NotAllowed("This confirmation id has already been used. Preview the order again to order more.")
    now = datetime.now(timezone.utc)
    if confirmation.expires_at <= now:
        raise NotAllowed("This confirmation has expired or was replaced by a newer preview. Preview the order again.")
    cart = describe(user, saved_cart)
    _require_orderable(user, cart)
    if confirmation.cart_fingerprint != _fingerprint(cart, user.address):
        raise NotAllowed("The cart or address has changed since the preview. Preview the order again.")

    confirmation.used_at = now
    if confirmation.needs_second_yes:
        second = await _new_confirmation(db, user, cart, needs_second_yes=False)
        return PlaceResult(
            status="confirm_again", confirmation_id=second.id,
            message=f"NOT ordered yet. The total is ₹{cart.total}, above ₹{SECOND_YES_ABOVE}. Ask the user to confirm "
                    "this amount, and only after they say yes, place the order with this new confirmation id.")

    order = Order(user_id=user.id, restaurant_id=cart.restaurant_id, confirmation_id=confirmation.id,
                  total=cart.total, address=user.address, eta_minutes=cart.eta_minutes, placed_at=now,
                  items=[OrderItem(dish_id=line.dish_id, name=line.name, unit_price=line.unit_price,
                                   quantity=line.quantity) for line in cart.items])
    db.add(order)
    saved_cart.items.clear()
    await db.flush()
    return PlaceResult(
        status="placed", message=f"Ordered. It should arrive in about {cart.eta_minutes} minutes.",
        order=PlacedOrder(order_id=str(order.id), restaurant_name=cart.restaurant_name, items=cart.items,
                          total=cart.total, address=user.address, eta_minutes=cart.eta_minutes))
