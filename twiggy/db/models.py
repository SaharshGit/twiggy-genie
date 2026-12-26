"""Database tables.

    restaurants, dishes      the catalogue, loaded from dataset/ and never changed by users
    users                    login and profile: address, diet, allergens, budget
    access_tokens            which user a bearer token belongs to (only a hash of the token is stored)
    carts, cart_items        one cart per user
    confirmations            ids given out by preview_order; place_order needs a valid one
    orders, order_items      placed orders, with names and prices as they were at the time
    chats, chat_messages     each user's conversation with Genie
    genie_days               what Genie spent on the AI models each day, for the daily limit

Money is whole rupees. Times are stored with their time zone.
Change tables only through a migration (migrations/), never by hand.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Enum, ForeignKey, Identity, Index, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        list[str]: ARRAY(Text),
        datetime: DateTime(timezone=True),
    }


class VegType(StrEnum):
    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


class Diet(StrEnum):
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


def text_enum(enum: type[StrEnum], name: str) -> Enum:
    """Stored as text, with a database check that only the listed values are allowed."""
    return Enum(enum, name=name, native_enum=False, create_constraint=True, length=20,
                values_callable=lambda e: [member.value for member in e])


def user_fk() -> Mapped[uuid.UUID]:
    """Every private row belongs to one user, and is deleted with them."""
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


# --- Catalogue ---


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(primary_key=True)  # R001, kept from the dataset
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    description: Mapped[str]  # UNTRUSTED: some contain prompt injections. Never send this to a model.
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]  # for display; is_open alone decides whether it takes orders
    is_open: Mapped[bool]
    price_band: Mapped[int]

    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="ck_dishes_spice_level"),
        CheckConstraint("price > 0", name="ck_dishes_price"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)  # D0001, kept from the dataset
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]  # not unique, even within one restaurant: always refer to dishes by id
    veg_type: Mapped[VegType] = mapped_column(text_enum(VegType, "ck_dishes_veg_type"))
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]]
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")


# --- Users ---


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("budget > 0", name="ck_users_budget"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str | None] = mapped_column(unique=True)  # empty for users made by /api/eval/token
    password_hash: Mapped[str | None]
    # Sign-up asks only for an email and password, so these start empty, which means "not answered yet".
    # For allergens that's different from an empty list, which means "no allergies".
    city: Mapped[str | None]
    diet: Mapped[Diet | None] = mapped_column(text_enum(Diet, "ck_users_diet"))
    allergens: Mapped[list[str] | None]
    address: Mapped[str | None]
    budget: Mapped[int | None]  # the user's usual limit for one order; empty means none
    is_eval: Mapped[bool] = mapped_column(default=False)  # made for a test run; safe to clean up later
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AccessToken(Base):
    __tablename__ = "access_tokens"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


# --- Cart and checkout ---


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)

    items: Mapped[list["CartItem"]] = relationship(cascade="all, delete-orphan", order_by="CartItem.added_at, CartItem.dish_id")


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_cart_items_quantity"),)

    cart_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())

    dish: Mapped[Dish] = relationship()


class Confirmation(Base):
    """One preview the user was shown. It allows one order, of exactly that cart, until it expires."""

    __tablename__ = "confirmations"

    id: Mapped[str] = mapped_column(primary_key=True)  # random, so it can't be guessed
    user_id: Mapped[uuid.UUID] = user_fk()
    cart_fingerprint: Mapped[str]  # changes when any dish, quantity or price in the cart changes
    total: Mapped[int]
    needs_second_yes: Mapped[bool]  # above the ₹2,000 limit: place_order must ask again
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]  # set once, when it's spent
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Order(Base):
    """A placed order. Its status isn't stored: it's worked out from placed_at, so it survives restarts."""

    __tablename__ = "orders"
    __table_args__ = (Index("ix_orders_user_id_placed_at", "user_id", "placed_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    # Unique: even two place_order calls at the same moment can't make two orders from one confirmation.
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)
    total: Mapped[int]
    address: Mapped[str]
    eta_minutes: Mapped[int]
    placed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    cancelled_at: Mapped[datetime | None]

    items: Mapped[list["OrderItem"]] = relationship(cascade="all, delete-orphan")
    restaurant: Mapped[Restaurant] = relationship()


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_order_items_quantity"),)

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    name: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]


# --- Genie's chat ---


class Chat(Base):
    """One conversation per user, like the cart."""

    __tablename__ = "chats"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    busy_until: Mapped[datetime | None]  # set while Genie is answering, so two replies can't run at once


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # rising, so it's also the order
    user_id: Mapped[uuid.UUID] = user_fk()
    message: Mapped[dict[str, Any]] = mapped_column(JSONB)  # as the models read it: text, tool calls, tool results
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class GenieDay(Base):
    """All users together. Nothing here says who spent it."""

    __tablename__ = "genie_days"

    day: Mapped[date] = mapped_column(primary_key=True)  # in Indian time
    rupees: Mapped[float]
    replies: Mapped[int]
